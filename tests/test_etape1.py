"""Étape 1 sans réseau : uv run python -m unittest discover tests"""

import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import config
import main
from services import flow
from steps import heroes, ideas, pick


def fake_ask(subject, count, already_proposed):
    start = len(already_proposed) + 1
    return [{"title": f"{subject} {n}", "brief": "b", "palette": "p"} for n in range(start, start + count)]


class Etape1(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.prompts = []  # un lot par appel à Flow
        for target in (
            patch.object(config, "ASSETS_DIR", self.root / "assets"),
            patch.object(ideas, "_ask", fake_ask),
            patch.object(flow, "open_page", lambda: nullcontext()),
            patch.object(flow, "generate", self.fake_generate),
            patch("subprocess.Popen"),
            patch("builtins.print"),
        ):
            target.start()
            self.addCleanup(target.stop)

    def fake_generate(self, page, requests, models):
        self.assertEqual(models, config.IMAGE_MODELS[1:])  # le modèle choisi, puis les replis
        prompts = [prompt for prompt, _ in requests]
        self.references = requests[0][1]
        self.prompts.append(prompts)
        for n in reversed(range(len(prompts))):  # dans le désordre
            if len(self.prompts) in (1, 3) and n == 1:
                continue  # Flow oublie une image
            yield n, Image.new("RGB", (8, 8), "red")

    def answer(self, *answers):
        return patch("builtins.input", side_effect=answers)

    def step(self, step, asset):
        if not step.done(asset):
            step.run([asset])

    def test_parcours(self):
        reference = self.root / "ma ref.JPG"
        Image.new("RGB", (8, 8)).save(reference)
        with self.answer("Épée à énergie", "absent.png", f"'{reference}'", "3", "2"):
            [asset] = main.ask_assets()
        self.assertEqual(asset.name, "epee_a_energie")
        self.assertTrue((asset / "refs" / "01.jpg").is_file())
        self.assertEqual(json.loads((asset / "request.json").read_text())["image_model"], config.IMAGE_MODELS[1])

        self.step(ideas, asset)
        self.step(heroes, asset)
        self.assertEqual(self.references, [asset / "refs" / "01.jpg"])
        self.assertFalse(heroes.done(asset))
        self.step(heroes, asset)  # relance : seule l'image manquante est redemandée
        self.assertEqual([len(p) for p in self.prompts], [3, 1])
        self.assertIn("Épée à énergie 2.", self.prompts[1][0])

        with self.answer("9", "²", "quit", "r une hache", "6"):  # saisies refusées, nouveau sujet, puis choix dans la 2e série
            self.step(pick, asset)
        self.assertIn("une hache 4.", self.prompts[2][0])
        request = json.loads((asset / "request.json").read_text())
        self.assertEqual((request["subject"], request["series"], request["chosen"]), ("une hache", 2, 6))
        self.assertEqual(len(list((asset / "proposals").glob("*.png"))), 5)
        self.assertTrue(all(step.done(asset) for step in (ideas, heroes, pick)))  # malgré l'image oubliée

        (asset / "hero_cut.png").touch()
        (asset / "hero.png").unlink()  # pour rechoisir
        with self.answer("r", "1"):
            self.step(pick, asset)
        self.assertEqual([len(p) for p in self.prompts], [3, 1, 3, 3])  # l'image oubliée n'est pas redemandée
        self.assertTrue((asset / "hero.png").is_file())
        self.assertFalse((asset / "hero_cut.png").exists())

        with self.answer("épée à énergie"):  # déjà demandé : repris sans question
            self.assertEqual(main.ask_assets(), [asset])

    def test_heros_depose_a_la_main(self):
        asset = config.ASSETS_DIR / "coffre"
        asset.mkdir(parents=True)
        (asset / "hero_cut.png").touch()
        with self.answer("coffre"):
            self.assertEqual(main.ask_assets(), [asset])
        self.assertTrue(all(step.done(asset) for step in main.STEPS[:4]))


if __name__ == "__main__":
    unittest.main()
