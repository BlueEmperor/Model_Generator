"""Étape 4 sans agent ; le contrôle et le bac à sable utilisent les vrais Blender et bwrap : uv run tests/lancer.py etape4"""

import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

import check
import config
import link
from services import blender, sandbox
from steps import clay, grid, pick_views, rebuild

CUBE = """
import bpy
material = bpy.data.materials.new("rouge")
material.use_nodes = True
material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1, 0, 0, 1)
bpy.ops.mesh.primitive_cube_add(size=1, location=({x}, 0, 0))
bpy.context.object.name = "cube"
bpy.context.object.data.materials.append(material)
"""
CAMERA = """
camera = bpy.data.objects.new("hero", bpy.data.cameras.new("hero"))
camera.location, camera.rotation_euler = (0, -4, 0), (1.5707963, 0, 0)
bpy.context.scene.collection.objects.link(camera)
bpy.context.scene.camera = camera
"""
# Un brut en plusieurs maillages, déplacés et tournés, et son dessin vu par une caméra connue, décentrée.
SCENE = """
import bpy, json, sys
from mathutils import Matrix
sys.path.append({scripts!r})
import scene as setup
bpy.ops.wm.read_factory_settings(use_empty=True)
for n, (size, place, turn) in enumerate((((1, .3, .5), (0, 0, 0), 0), ((.3, .6, .2), (-.3, -.4, -.1), .2), ((.2, .2, .7), (.3, 0, .5), .3))):
    bpy.ops.mesh.primitive_cube_add(size=1, location=place, rotation=(0, 0, turn))
    bpy.context.object.scale = size
    material = bpy.data.materials.new(str(n))
    material.diffuse_color = [(1, .2, .2, 1), (.2, 1, .2, 1), (.2, .2, 1, 1)][n]
    bpy.context.object.data.materials.append(material)
bpy.ops.export_scene.gltf(filepath=sys.argv[-1] + "/raw.glb")
scene = bpy.context.scene
scene.camera = setup.hero_camera(json.loads(sys.argv[-2]))
setup.flat_light().color_type = "MATERIAL"
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.render.resolution_x, scene.render.resolution_y = 600, 400
setup.render(scene, sys.argv[-1] + "/hero_cut.png")
"""
EMPTY = "import bpy\nbpy.ops.wm.read_factory_settings(use_empty=True)\n"
EXPORT = "import sys\nbpy.ops.export_scene.gltf(filepath=sys.argv[-1])\n"


class Etape4(unittest.TestCase):

    def test_commandes_dans_le_bac_a_sable(self):
        """L'agent ne voit que rebuild.TOOLS : un module de src/ oublié là ferait échouer tous ses contrôles et ses outils."""
        script = f"import sys; sys.path.insert(0, {str(config.CODE)!r}); import check, outils"
        readable = [*(config.CODE / tool for tool in rebuild.TOOLS), config.ROOT / ".venv"]
        code = sandbox.run(["sh", "-c", shlex.join([sys.executable, "-c", script])], cwd=config.CODE, readable=readable, writable=[])
        self.assertEqual(code, 0)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Mes objets d'été {v2}"  # accolades, espaces, accents et apostrophe : le contrôle et le bac à sable doivent suivre
        self.asset = self.root / "objets" / "cube-1a2b3c"
        (self.asset / "rebuild").mkdir(parents=True)
        (self.asset / "objet.json").write_text(json.dumps({"title": "Cube / à l'échelle", "used": {"AGENT": "codex"}}))
        Image.new("RGBA", (64, 64), "red").save(self.asset / "hero_cut.png")
        for target in (patch("builtins.print"), patch.object(config, "CLAY_SIZE", 256), patch.object(check, "PANEL", 256)):
            target.start()
            self.addCleanup(target.stop)

    def test_controle(self):
        """Un brut cubique, une reconstruction décalée d'un vingtième vers +X."""
        raw = self.asset / "trellis" / "trellis2_1024" / "raw.glb"
        raw.parent.mkdir(parents=True)
        build, views = self.asset / "rebuild" / "build.py", self.asset / "views"
        build.write_text(EMPTY + CUBE.format(x=0) + EXPORT)
        blender.run(build, raw)
        views.mkdir()
        blender.run(clay.SCRIPT, raw, views, 0, config.CLAY_SIZE, views / "cameras.json")
        for view in pick_views.VIEWS:
            (views / f"clay_{view}.png").copy(views / f"{view}.png")
        Image.new("RGB", (64, 64), "white").save(self.asset / "hero.png")

        build.write_text(CUBE.format(x=0.05) + CAMERA)
        seen = {"matrix": [[1, 0, 0, 0], [0, 0, -1, -4], [0, 1, 0, 0], [0, 0, 0, 1]], "distance": 4, "lens": 50, "shift_x": 0, "shift_y": 0}
        (views / "camera_heros.json").write_text(json.dumps(seen | {"shift_x": 9}))  # un ancien travail garde sa propre caméra
        (self.asset / "rebuild" / "notes.md").write_text("notes")
        with patch.object(config, "CLAY_SIZE", 128):  # réglage changé après l'étape 3 : la taille des rendus argile fait foi
            folder = check.check(self.asset)
        self.assertEqual(folder.name, "001")
        self.assertEqual((folder / "notes.md").read_text(), "notes")
        measures = json.loads((folder / "measures.json").read_text())
        self.assertEqual(measures["triangles"], 12)
        self.assertEqual(measures["pieces_non_etanches"], {})
        self.assertAlmostEqual(measures["silhouettes"]["left"], 1, delta=0.02)
        self.assertAlmostEqual(measures["silhouettes"]["front"], 0.95 / 1.05, delta=0.02)
        self.assertLess(measures["asymetrie_modele"]["p95"], 0.1)  # symétrique autour de son propre milieu
        self.assertAlmostEqual(measures["distance_modele_vers_brut"]["p95"], 5, delta=0.2)
        with Image.open(folder / "render_front.png") as image:
            r, g, b, a = image.getpixel((128, 128))
            self.assertTrue(r > 100 and g < 60 and b < 60 and a == 255)  # l'aplat du matériau, lu dans la texture

        (views / "camera_heros.json").unlink()
        with self.assertRaisesRegex(RuntimeError, "camera_heros.json n'existe pas"):
            build.write_text(CUBE.format(x=0.05))
            check.check(self.asset)
        (views / "camera_heros.json").write_text(json.dumps(seen))  # la même que CAMERA
        self.assertEqual(json.loads((check.check(self.asset) / "measures.json").read_text())["silhouettes"], measures["silhouettes"])

        build.write_text("raise ValueError('boum')")
        with self.assertRaisesRegex(RuntimeError, "boum"):
            check.check(self.asset)
        self.assertEqual([p.name for p in check.passes(self.asset)], ["001", "002"])  # une passe ratée n'apparaît pas

    def test_camera_du_heros(self):
        """La caméra fournie voit chaque point du brut au même pixel que celle du dessin, quel que soit l'avant de l'objet."""
        turned = Rotation.from_euler("zxz", (0, 68, 35), degrees=True).as_matrix()  # vue de trois quarts, d'un peu au-dessus
        known = np.eye(4)
        known[:3, :3], known[:3, 3] = turned, turned @ (0.1, 0.1, 5)
        about = {"matrix": known.tolist(), "distance": 5, "lens": 70, "shift_x": 0.05, "shift_y": -0.02}
        script = self.root / "scene.py"
        script.write_text(SCENE.format(scripts=str(config.CODE / "blender_scripts")))
        blender.run(script, json.dumps(about), self.root)
        points = np.array([(-0.5, -0.15, -0.25), (0.5, 0.15, 0.25), (-0.3, -0.7, -0.1), (0.3, 0, 0.85)])

        def pixels(camera, points):
            matrix = np.array(camera["matrix"])
            x, y, z = ((points - matrix[:3, 3]) @ matrix[:3, :3]).T
            return (300, 200) + 600 * np.stack([-camera["shift_x"] - x / z * camera["lens"] / 36, camera["shift_y"] + y / z * camera["lens"] / 36], 1)

        def found(turn):
            asset = self.root / "objets" / str(turn)
            raw = asset / "trellis" / "local" / "raw.glb"
            raw.parent.mkdir(parents=True)
            (asset / "views").mkdir()
            (self.root / "raw.glb").copy(raw)
            (self.root / "hero_cut.png").copy(asset / "hero_cut.png")
            (asset / "views" / "cameras.json").write_text(json.dumps({"turn": turn}))
            rebuild.place_camera(asset)
            return json.loads((asset / "views" / "camera_heros.json").read_text())

        with ThreadPoolExecutor() as pool:
            for turn, camera in zip((0, 90, 180), pool.map(found, (0, 90, 180))):
                front = points @ Rotation.from_euler("z", turn, degrees=True).as_matrix().T
                np.testing.assert_allclose(pixels(camera, front), pixels(about, points), atol=6, err_msg=f"turn {turn}")

    def step(self, writes, code=0, expected=""):
        def fake_agent(asset, prompt):
            command = re.search("Commande de contrôle : (.*)", prompt)[1]
            self.assertEqual(shlex.split(command)[1:], [str(config.CODE / "check.py"), str(asset)])
            self.assertIn("« Cube / à l'échelle »", prompt)
            self.assertIn(expected, prompt)
            tools = re.search("Outils, .* : (.*) <commande>", prompt)[1]
            self.assertEqual(shlex.split(tools)[1:], [str(config.CODE / "outils.py"), str(asset)])
            for name, text in (writes if isinstance(writes, dict) else dict.fromkeys(["build.py", *writes], "ok")).items():
                (asset / "rebuild" / name).write_text(text)
                time.sleep(0.01)  # deux fichiers écrits de suite peuvent avoir la même date
            return code

        def fake_check(asset):
            (asset / "model.glb").write_text("modèle")
            return asset

        with patch.object(rebuild, "run_agent", fake_agent), patch.object(check, "check", fake_check), patch.object(rebuild, "place_camera"), patch.object(grid, "done", return_value=True):
            rebuild.run([self.asset])
        return rebuild.done(self.asset)

    def test_etape(self):
        self.assertFalse(self.step(["report.md"], code=1))  # quota épuisé
        self.assertFalse(self.step([]))  # arrêté sans rapport ; celui de l'essai précédent ne compte pas
        output = self.asset.with_name("sortie")
        project = self.root / "projet.json"
        project.write_text(json.dumps({"output": str(output)}))
        self.assertTrue(self.step(["report.md", "critique_1.md", "critique_2.md"]))
        self.assertEqual([p.name for p in output.iterdir()], ["Cube - à l'échelle 1a2b3c.glb"])
        project.write_text(json.dumps({"output": str(self.asset / "hero_cut.png")}))  # impossible à créer : le modèle est livré quand même
        self.assertTrue(self.step(["report.md"]))

    def test_avertissements(self):
        """Une livraison jamais jugée, ou un défaut important encore ouvert : c'est dit, et le modèle est livré quand même."""
        row = "| N° | Priorité | Zone | Attendu | État |\n|---|---|---|---|---|\n| 7 | 1 | hero 1,2,3,4 | Lame droite | {} |\n| 8 | 2 | hero 1,2,3,4 | Rivets | à corriger |\n"
        critiques = dict.fromkeys(["critique_1.md", "critique_2.md", "critique_3.md"], "ok")
        cases = [
            ({"build.py": "", **critiques, "defauts.md": row.format("corrigé")}, []),
            ({**critiques, "build.py": "", "defauts.md": row.format("écarté : absent du héros")}, ["changé après"]),
            ({"build.py": "", **critiques, "defauts.md": row.format("à vérifier")}, ["n° 7$"]),
        ]
        for writes, expected in cases:
            with patch.object(link, "event") as event:
                self.assertTrue(self.step(writes | {"report.md": "ok"}))
            warnings = [call.args[1] for call in event.call_args_list if call.args[3:] == ("warning",)]
            self.assertEqual(len(warnings), len(expected), warnings)
            for text, pattern in zip(warnings, expected):
                self.assertRegex(text, pattern)

    def test_reprise(self):
        """Repartir de la passe 2 sur 3 : rien de la suite ne reste visible, tout est archivé, la demande arrive à l'agent."""
        rebuild_dir = self.asset / "rebuild"
        for n in (1, 2, 3):
            folder = rebuild_dir / "passes" / f"{n:03d}"
            folder.mkdir(parents=True)
            (folder / "build.py").write_text(f"passe {n}")
        (rebuild_dir / "passes" / "002" / "notes.md").write_text("notes de la passe 2")
        (rebuild_dir / "passes" / "002" / "defauts.md").write_text("liste de la passe 2")
        for name in ("build.py", "notes.md", "defauts.md", "critique_1.md", "critique_3.md", "report.md", "model.glb", "essai.py"):
            (rebuild_dir / name).write_text("fin")

        for wrong in (0, 4):
            with self.assertRaises(ValueError):
                rebuild.restart(self.asset, wrong)
        self.assertTrue(rebuild.done(self.asset))  # un mauvais numéro ne touche à rien

        rebuild.restart(self.asset, 2, " Affine la lame ")
        self.assertEqual([p.name for p in check.passes(self.asset)], ["001", "002"])
        self.assertEqual({p.name for p in rebuild_dir.iterdir()}, {"passes", "build.py", "notes.md", "defauts.md", "reprise.md"})
        self.assertEqual((rebuild_dir / "defauts.md").read_text(), "liste de la passe 2")
        self.assertEqual((rebuild_dir / "build.py").read_text(), "passe 2")
        self.assertEqual((rebuild_dir / "notes.md").read_text(), "notes de la passe 2")
        archive = self.asset / "archives" / "reprise_01" / "rebuild"
        self.assertEqual((archive / "model.glb").read_text(), "fin")
        self.assertTrue((archive / "passes" / "003").is_dir())

        self.assertEqual(json.loads((archive.parent / "reglages.json").read_text()), {"AGENT": "codex"})
        for part in ("passe 002", "Affine la lame"):
            self.assertFalse(self.step(["notes.md"], expected=part))  # interrompu : la demande reste pour le lancement suivant
        rebuild.restart(self.asset, 2, "Affine la lame")  # recommencer : rien de l'essai abandonné ne reste
        self.assertEqual((rebuild_dir / "notes.md").read_text(), "notes de la passe 2")
        rebuild_dir.rename(self.asset / "rebuild.tmp")  # comme si `restart` avait été coupé avant sa dernière ligne
        self.assertTrue(self.step(["report.md"], expected="Affine la lame"))
        self.assertFalse((rebuild_dir / "reprise.md").exists())

        rebuild.restart(self.asset, 2)  # dernière passe : les notes du moment sont gardées, la première archive aussi
        self.assertEqual((archive / "model.glb").read_text(), "fin")
        self.assertTrue((self.asset / "archives" / "reprise_03" / "rebuild" / "model.glb").is_file())
        self.assertNotIn("Demande de l'utilisateur", (rebuild_dir / "reprise.md").read_text())

    def test_vues_manquantes(self):
        with patch.object(rebuild, "run_agent") as agent:
            rebuild.run([self.asset])
        agent.assert_not_called()

    def test_arret(self):
        """Arrêter pendant que l'agent travaille ferme tout ce qu'il a lancé, même détaché, et garde son travail."""
        script = f"""
import signal, sys
signal.signal(signal.SIGINT, signal.default_int_handler)
sys.path.insert(0, {str(config.CODE)!r})
from pathlib import Path
import config
from steps import rebuild
config.AGENTS["test"], config.AGENT = ["bash", "-c"], "test"
rebuild.run_agent(Path({str(self.asset)!r}), "echo ok > rebuild/notes.md; setsid sleep 61.25 & sleep 61.25")
"""
        process = subprocess.Popen([sys.executable, "-c", script], start_new_session=True, stderr=subprocess.DEVNULL)
        notes = self.asset / "rebuild" / "notes.md"
        deadline = time.monotonic() + 15
        while not notes.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        os.killpg(process.pid, signal.SIGINT)
        self.assertNotEqual(process.wait(10), 0)
        working = lambda: "sleep 61.25" in subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True).stdout.splitlines()
        deadline = time.monotonic() + 5
        while working() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(working())
        self.assertEqual(notes.read_text(), "ok\n")

    def test_bac_a_sable(self):
        """L'agent lit les consignes et ses références, rien d'autre, et n'écrit que dans rebuild/."""
        (self.asset / "proposals").mkdir()
        (self.asset / "archives").mkdir()
        neighbour = self.asset.with_name("autre_objet")
        neighbour.mkdir()
        (self.root / "projet.json").write_text("{}")
        script = f"""
            test -r {rebuild.GUIDES}/reconstruction.md && test -r hero_cut.png || exit 1
            for hidden in proposals archives objet.json ../../projet.json "{neighbour}" {Path.home()}/.ssh {Path.home()}/.claude {config.ROOT}/notes {config.ROOT}/assets {config.ROOT}/donnees/projets.json; do
                test -e "$hidden" && exit 2
            done
            for forbidden in hero_cut.png {config.CODE}/config.py {config.ROOT}/nouveau; do
                touch $forbidden 2> /dev/null && exit 3
            done
            blender -b --version > rebuild/version.txt
        """
        for agent, models in config.AGENT_MODELS.items():
            self.assertTrue({"{model}", "high"} <= {*config.AGENTS[agent], *set.intersection(*(set(efforts) for _, efforts in models.values()))}, agent)
        self.assertIn(config.AGENT_EFFORT, config.AGENT_MODELS[config.AGENT][config.AGENT_MODEL][1])
        with patch.dict(config.AGENTS, {"test": ["bash", "-c"]}), patch.object(config, "AGENT", "test"):
            self.assertEqual(rebuild.run_agent(self.asset, script), 0)
        self.assertIn("Blender", (self.asset / "rebuild" / "version.txt").read_text())
