"""Étape 3 sans Blender ni réseau : uv run python -m unittest discover tests"""

import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

import config
import link
from services import blender, flow
from steps import clay, grid, pick_views, views


def square(offset=0):
    image = Image.new("RGB", (400, 400), (254, 254, 254))  # le fond de Blender et de Flow n'est pas parfaitement blanc
    ImageDraw.Draw(image).rectangle((100 + offset, 100, 299 + offset, 299), fill="gray")
    return image


class Etape3(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.asset = Path(folder.name) / "petit_coffre"
        raw = self.asset / "trellis" / "trellis2_1024" / "raw.glb"
        raw.parent.mkdir(parents=True)
        raw.touch()
        Image.new("RGBA", (8, 8)).save(self.asset / "hero_cut.png")
        self.turns, self.painted, self.forget = [], [], {"top"}
        for target in (
            patch.object(blender, "run", self.fake_blender),
            patch.object(flow, "open_page", lambda: nullcontext()),
            patch.object(flow, "generate", self.fake_generate),
            patch("builtins.print"),
        ):
            target.start()
            self.addCleanup(target.stop)

    def fake_blender(self, script, glb, folder, turn, size, cameras_file):
        self.turns.append(turn)
        for view in views.CAMERAS:
            square().save(folder / f"clay_{view}.png")
        camera = {"center": [0, 0, 0], "right": [0, 1, 0], "up": [0, 0, 1], "scale": 2}
        cameras_file.write_text(json.dumps({"turn": turn, "views": dict.fromkeys(views.CAMERAS, camera)}))

    def fake_generate(self, page, requests, models):
        self.assertEqual(models, config.IMAGE_MODELS)
        for n, (prompt, references) in reversed(list(enumerate(requests))):  # dans le désordre
            view = references[0].stem.removeprefix("clay_")
            self.assertIn("Object: petit coffre.", prompt)
            self.assertIn(views.CAMERAS[view], prompt)
            self.assertEqual(references[1], self.asset / "hero.png")
            self.painted.append(view)
            if view in self.forget:  # Flow oublie une image
                self.forget.remove(view)
                continue
            yield n, square(), models[0], prompt

    def step(self, step, asks=False, **answer):
        """`answer` : ce que la page a laissé dans la fiche. `asks` : l'étape doit poser sa question."""
        self.assertFalse(step.done(self.asset))
        (self.asset / "objet.json").write_text(json.dumps({"answer": answer}))
        with self.assertRaises(link.Waiting) if asks else nullcontext():
            step.run([self.asset])

    def test_parcours(self):
        self.step(clay, asks=True)
        self.step(clay, name="front", view="left")  # sans refaire le premier rendu
        self.assertEqual(self.turns, [0, -90])
        self.assertTrue(clay.done(self.asset))
        with Image.open(self.asset / "hero.png") as hero:  # tiré du héros détouré, sur fond blanc
            self.assertEqual((hero.mode, hero.getpixel((0, 0))), ("RGB", (255, 255, 255)))

        self.step(views)
        self.assertEqual(self.painted, list(reversed(views.CAMERAS)))
        kept = dict.fromkeys(pick_views.VIEWS, 0)
        self.step(pick_views, asks=True)
        # Vue oubliée jamais repeinte d'office, essai inexistant refusé, dos repeint une seule fois, puis premier dos gardé.
        with self.assertRaisesRegex(ValueError, "aucun essai"):
            pick_views.choose(self.asset, kept, ["back"])
        again = pick_views.choose(self.asset, kept, ["back", "top"])
        self.assertEqual(again["redo"], {"back": 1, "top": 0})
        for _ in range(2):  # la seconde fois : coupée juste après la peinture, puis reprise
            self.step(pick_views, asks=True, name="views", **again)
        self.assertEqual(self.painted[6:], ["top", "back"])
        with self.assertRaisesRegex(ValueError, "n'existe pas"):
            pick_views.choose(self.asset, kept | {"back": 9}, [])
        self.assertIsNone(pick_views.choose(self.asset, kept, []))
        self.assertEqual(len(views.attempts(self.asset, "back")), 2)

        self.step(grid)
        self.assertTrue(grid.done(self.asset))
        with Image.open(self.asset / "views" / "grid" / "front.png") as image:  # recadrée sur l'objet, 16 px de marge
            self.assertEqual(image.size, (232 + 2 * grid.MARGIN,) * 2)
        (self.asset / "views" / "back.png").unlink()  # pour rechoisir
        pick_views.choose(self.asset, kept, [])
        self.assertFalse(grid.done(self.asset))  # les grilles sont à refaire

        (self.asset / "views" / "attempts" / "back_01.png").unlink()
        views.paint({self.asset: ["back"]})
        self.assertEqual([f.name for f in views.attempts(self.asset, "back")], ["back_02.png", "back_03.png"])

        (self.asset / "views" / "cameras.json").unlink()  # pour corriger l'avant : tout ce qui en dépend est refait
        self.step(clay, asks=True)
        self.step(clay, name="front", view="back")
        self.assertFalse(views.done(self.asset) or pick_views.done(self.asset))

    def test_validation_automatique(self):
        """Six vues au seuil, égalité comprise, passent seules. Une seule absente ou sous le seuil : tout attend, sans repeinte."""
        self.step(clay, asks=True)
        self.step(clay, name="front", view="front")
        self.step(views)  # Flow oublie le dessus
        scores = dict.fromkeys(pick_views.VIEWS, 0.95)

        def run(asks, auto=True, **answer):
            (self.asset / "objet.json").write_text(json.dumps({"settings": {"AUTO_VIEWS": auto, "VIEW_MIN_IOU": 0.95}, "answer": answer}))
            with self.assertRaises(link.Waiting) if asks else nullcontext():
                pick_views.run([self.asset])
            self.assertEqual(pick_views.done(self.asset), not asks)

        with patch.object(pick_views, "score", lambda _clay, painted: scores[painted.stem.rpartition("_")[0]]):
            run(asks=True)
            self.assertEqual(len(self.painted), 6)
            views.paint({self.asset: ["top"]})
            scores["left"] = 0.949
            run(asks=True)
            self.assertEqual(len(self.painted), 7)
            scores["left"] = 0.95
            run(asks=True, auto=False)
            # Après une repeinte demandée, l'essai gardé par l'utilisateur est celui qui est validé.
            run(asks=False, name="views", kept={"front": 0}, redo={"back": 1})
        self.assertEqual((self.painted[7:], len(views.attempts(self.asset, "back"))), (["back"], 2))

    def test_objet_sans_brut(self):
        (self.asset / "trellis" / "trellis2_1024" / "raw.glb").unlink()
        for step in (clay, views, pick_views, grid):
            self.step(step)
        (self.asset / "trellis" / "trellis2_1024" / "raw.glb").touch()
        (self.asset / "hero_cut.png").unlink()  # brut présent, héros disparu
        self.step(clay)
        self.assertEqual(self.painted, [])

    def test_silhouette(self):
        a, b = self.asset / "a.png", self.asset / "b.png"
        square().save(a)
        square(offset=100).save(b)
        self.assertEqual(pick_views.silhouette_iou(a, a), 1)
        self.assertAlmostEqual(pick_views.silhouette_iou(a, b), 1 / 3, places=1)
        white_panel = square()
        ImageDraw.Draw(white_panel).rectangle((150, 150, 249, 249), fill="white")
        white_panel.save(b)
        self.assertEqual(pick_views.silhouette_iou(a, b), 1)  # panneau blanc : même silhouette
        self.assertLess(pick_views.silhouette_iou(b, a), 0.8)  # vrai trou de l'argile bouché par Flow

    def test_grille(self):
        # 400 px pour 2 unités, centre de l'image en y = 0,5 et z = 0 ; l'image de droite va vers -Y.
        camera = {"center": [0, 0.5, 0], "right": [0, -1, 0], "up": [0, 0, 1], "scale": 2}
        image = grid.ruled(Image.new("RGB", (400, 400), "white"), camera, (100, 50, 350, 350))
        blue = [x for x in range(image.width) if image.getpixel((x, grid.MARGIN + 5))[2] > image.getpixel((x, grid.MARGIN + 5))[0] + 50]
        self.assertIn(grid.MARGIN + 200, blue)  # y = 0 est à 0,5 unité du centre, donc au pixel 300 de l'image
        self.assertLessEqual(len(blue), 3)
        blue = [y for y in range(image.height) if image.getpixel((grid.MARGIN + 5, y))[2] > image.getpixel((grid.MARGIN + 5, y))[0] + 50]
        self.assertIn(grid.MARGIN + 150, blue)  # z = 0 au centre, pixel 200 de l'image


if __name__ == "__main__":
    unittest.main()
