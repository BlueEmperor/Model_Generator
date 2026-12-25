"""Les outils de l'agent de reconstruction, avec les vrais Blender et bwrap : uv run tests/lancer.py test_outils"""

import contextlib
import io
import json
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

import check
import config
import outils
from services import blender
from steps import rebuild
from test_etape4 import SCENE

TURN = 90
# La caméra de la scène d'essai, de trois quarts et décentrée. SCENE est écrite dans le repère du fichier : le contrôle la tourne ensuite de TURN.
AXES = Rotation.from_euler("zxz", (0, 68, 35), degrees=True).as_matrix()
PLACE = AXES @ (0.1, 0.1, 5)
LENS, SHIFT = 70, (0.05, -0.02)
UPRIGHT = Rotation.from_euler("z", TURN, degrees=True).as_matrix()
# Dans le repère tourné : un bloc doublé en hauteur par un modificateur, contre la face avant du brut (+X), et une pièce cachée qui ne compte pas.
BUILD = """
import bpy
material = bpy.data.materials.new("vert")
material.use_nodes = True
material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 1, 0, 1)
for name, size, place in (("bloc", .2, (.15, 0, .1)), ("cachee", 3, (0, 0, 0))):
    bpy.ops.mesh.primitive_cube_add(size=size, location=place)
    bpy.context.object.name = name
    bpy.context.object.data.materials.append(material)
    bpy.context.object.hide_render = name == "cachee"
array = bpy.data.objects["bloc"].modifiers.new("copie", "ARRAY")
array.count, array.relative_offset_displace = 2, (0, 0, 1)
"""


def camera(turn: np.ndarray) -> dict:
    matrix = np.eye(4)
    matrix[:3, :3], matrix[:3, 3] = turn @ AXES, turn @ PLACE
    return {"matrix": matrix.tolist(), "distance": 5, "lens": LENS, "shift_x": SHIFT[0], "shift_y": SHIFT[1]}


ON_BLOCK = (0.05, -0.25, 0.1)  # le milieu de sa face avant, dans le repère du fichier


def pixel(place: tuple) -> np.ndarray:
    """Où la caméra d'essai voit ce point, dans l'image de 600 × 400."""
    x, y, z = (np.array(place) - PLACE) @ AXES
    return np.array((300, 200)) + 600 * np.array((-SHIFT[0] - x / z * LENS / 36, SHIFT[1] + y / z * LENS / 36))


class Outils(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.asset = Path(folder.name) / "Mes objets d'été {v2}" / "objets" / "scene-1a2b3c"
        raw, views, one = cls.asset / "trellis" / "local", cls.asset / "views", cls.asset / "rebuild" / "passes"
        for path in (raw, views, one / "001", one / "002"):
            path.mkdir(parents=True)
        script = cls.asset / "scene.py"
        script.write_text(SCENE.format(scripts=str(config.CODE / "blender_scripts")))
        blender.run(script, json.dumps(camera(np.eye(3))), cls.asset)
        (cls.asset / "raw.glb").rename(raw / "raw.glb")
        with Image.open(cls.asset / "hero_cut.png") as image:
            Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert("RGB").save(cls.asset / "hero.png")
        (views / "cameras.json").write_text(json.dumps({"turn": TURN}))
        (views / "camera_heros.json").write_text(json.dumps(camera(UPRIGHT)))
        for number, color in (("001", (255, 0, 0, 255)), ("002", (0, 0, 255, 255))):  # moitié gauche pleine, moitié droite vide
            for name, size in (("render_hero", (600, 400)), ("render_left", (200, 200))):
                image = Image.new("RGBA", size)
                image.paste(color, (0, 0, size[0] // 2, size[1]))
                image.save(one / number / f"{name}.png")
        Image.new("RGB", (100, 100), "#102030").save(views / "left.png")  # Flow ne rend pas la taille du rendu
        clay = Image.new("RGB", (200, 200), "white")
        clay.paste("gray", (0, 0, 100, 200))
        clay.save(views / "clay_left.png")

    def setUp(self):
        self.build = self.asset / "rebuild" / "build.py"
        self.build.write_text(BUILD)
        panel = patch.object(check, "PANEL", 300)
        panel.start()
        self.addCleanup(panel.stop)

    def said(self, command, *args) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            command(self.asset, list(args))
        return output.getvalue()

    def test_point(self):
        """Des points connus sur les trois maillages du brut, puis le bloc, devant lui."""
        small = Rotation.from_euler("z", 0.2).as_matrix() @ (0.05, -0.3, 0.02) + (-0.3, -0.4, -0.1)  # face avant du petit cube tourné
        known = [(-0.2, -0.15, 0.2), (-0.4, -0.15, 0.2), tuple(small), (0.3, 0, 0.85)]
        pixels = [np.floor(pixel(place)).astype(int) for place in known]
        output = self.said(outils.point, *(f"{x},{y}" for x, y in pixels), "0,0")
        found = [[float(value) for value in re.findall(r"[XYZ] ([+-][\d.]+)", line)] for line in output.splitlines() if line.strip().startswith("brut")]
        for place, hit in zip(known, found):
            self.assertLessEqual(np.abs(pixel(UPRIGHT.T @ hit) - pixel(place)).max(), 1)
            self.assertLess(np.linalg.norm(UPRIGHT.T @ hit - place), 0.02)  # la bonne face, pas seulement le bon rayon
        self.assertEqual(output.split("0,0\n")[1].split(), ["brut", "rien", "reconstruction", "rien"])
        for wrong in ("600,10", "-1,5", "5", "a,b"):
            with self.assertRaisesRegex(ValueError, wrong):
                outils.point(self.asset, [wrong])

        x, y = np.floor(pixel(ON_BLOCK)).astype(int)
        output = self.said(outils.point, f"{x},{y}")
        self.assertIn("pièce « bloc »", output)
        self.assertIn("reconstruction plus près", output)

    def test_coupe(self):
        output = self.said(outils.coupe, "z", "-0.1", "0.8", "9")
        numbers = [[float(value) for value in re.findall(r"étendue ([\d.]+)", line)] for line in output.splitlines()]
        c, s = np.cos(0.2), np.sin(0.2)  # le deuxième maillage dépasse du premier, vers l'avant et sur le côté
        np.testing.assert_allclose(numbers[1], (0.15 + 0.4 + 0.3 * c + 0.15 * s, 0.5 + 0.3 + 0.15 * c + 0.3 * s), atol=2e-4)
        np.testing.assert_allclose(numbers[5], [0.2 * (np.cos(0.3) + np.sin(0.3))] * 2, atol=2e-4)
        self.assertIn("rien à cette cote ; l'objet va de +0.0000 à +0.4000 sur Z", output)
        self.assertEqual(output.count("rien à cette cote"), 4)
        self.assertIn("l'objet va de -0.2500 à +0.8500 sur Z", output)
        images = [line.strip() for line in output.splitlines() if line.endswith(".png")]
        self.assertEqual([Path(path).is_file() for path in images], [True, True])  # rien à dessiner hors de l'objet

        output = self.said(outils.coupe, "Z", "0.3")  # dans la copie du modificateur
        self.assertIn("reconstruction  X +0.0500 à +0.2500 (étendue 0.2000)   Y -0.1000 à +0.1000 (étendue 0.2000)", output)
        for wrong in ([], ["W", "1"], ["X"], ["X", "abc"]):
            with self.assertRaises(ValueError):
                outils.coupe(self.asset, wrong)

    def test_zoom(self):
        output = self.said(outils.zoom, "hero", "200,-50,500,100", "310,0,400,50", "--passe", "1")
        self.assertIn("200,0,500,100\n", output)  # ramenée dans l'image
        self.assertEqual(re.findall(r"passe 00\d +(.*)", output), ["#ff0000", "#0000ff", "que du fond", "que du fond"])
        with Image.open(output.splitlines()[-1]) as sheet:
            self.assertEqual(sheet.width, 3 * 300)
        output = self.said(outils.zoom, "left", "50,50,150,150")
        self.assertEqual(re.findall("#.*", output), ["#102030", "#0000ff"])
        for wrong, message in (
            ([], "Vue"), (["dessus", "0,0,9,9"], "Vue"), (["hero"], "Zone manquante"), (["hero", "0,0,9"], "illisible"), (["hero", "0, 0"], "illisible"),
            (["hero", "9,9,3,20"], "vide"), (["hero", "700,0,900,50"], "hors de l'image"), (["hero", "0,0,9,9", "--passe", "7"], "001, 002"), (["hero", "0,0,9,9", "--passe"], "introuvable"),
        ):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, message):
                outils.zoom(self.asset, wrong)
        with patch.object(check, "passes", return_value=[]), self.assertRaisesRegex(ValueError, "Aucune passe"):
            outils.zoom(self.asset, ["hero", "0,0,9,9"])

    def test_apercu(self):
        x, y = np.floor(pixel(ON_BLOCK)).astype(int)
        output = self.said(outils.apercu, f"{x - 5},{y - 5},{x + 5},{y + 5}")
        r, g, b = bytes.fromhex(re.search("build.py actuel +#(.*)", output)[1])
        self.assertTrue(g > 100 and r < 60 and b < 60)
        with Image.open(self.asset / "rebuild" / "tmp" / "apercu.png") as image:
            self.assertEqual(image.size, (600, 400))
        self.assertEqual([folder.name for folder in check.passes(self.asset)], ["001", "002"])

    def test_dans_le_bac_a_sable(self):
        """Comme l'agent les lance ; une erreur de build.py y montre sa trace, sans celle de l'outil."""
        tool = shlex.join([sys.executable, str(config.CODE / "outils.py"), str(self.asset)])
        script = f"""
            {tool} zoom hero 0,0,300,200 > rebuild/zoom.txt || exit 1
            {tool} point 300,200 > rebuild/point.txt || exit 2
            echo "raise ValueError('boum')" > rebuild/build.py
            {tool} apercu 2> rebuild/erreur.txt && exit 3
            exit 0
        """
        with patch.dict(config.AGENTS, {"test": ["bash", "-c"]}), patch.object(config, "AGENT", "test"):
            self.assertEqual(rebuild.run_agent(self.asset, script), 0)
        said = lambda name: (self.asset / "rebuild" / name).read_text()
        self.assertIn("passe 002", said("zoom.txt"))
        self.assertIn("brut", said("point.txt"))
        self.assertIn("ValueError: boum", said("erreur.txt"))
        self.assertNotIn("src/outils.py", said("erreur.txt"))
