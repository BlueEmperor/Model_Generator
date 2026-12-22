"""Étape 1 sans réseau : uv run python -m unittest discover tests"""

import base64
import io
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import config
import link
import pipeline
from services import flow
from steps import heroes, ideas, pick, trellis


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
            patch("builtins.print"),
            patch.object(trellis, "archive_remote"),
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
        return patch.object(link, "ask", side_effect=answers)

    def step(self, step, asset):
        if not step.done(asset):
            step.run([asset])

    def test_parcours(self):
        content = io.BytesIO()
        Image.new("RGB", (8, 8)).save(content, "JPEG")
        reference = "data:image/jpeg;base64," + base64.b64encode(content.getvalue()).decode()
        wanted = {"subject": " Épée à énergie ", "references": [reference]}
        with patch.object(config, "PROPOSALS", 3), patch.object(config, "IMAGE_MODEL", config.IMAGE_MODELS[1]):
            with self.assertRaisesRegex(ValueError, "référence"):
                pipeline.create([wanted, {"subject": "hache", "references": ["data:image/png;base64,AAAA"]}])
            self.assertFalse(config.ASSETS_DIR.exists())  # une image refusée : rien n'est créé
            [asset] = pipeline.create([wanted])
        trellis.archive_remote.assert_called_once_with(asset)  # un brut du même nom, resté sur Drive, ne doit pas revenir
        self.assertEqual(asset.name, "epee_a_energie")
        self.assertTrue((asset / "refs" / "01.jpg").is_file())
        request = json.loads((asset / "request.json").read_text())
        self.assertEqual((request["subject"], request["image_model"]), ("Épée à énergie", config.IMAGE_MODELS[1]))

        self.step(ideas, asset)
        self.step(heroes, asset)
        self.assertEqual(self.references, [asset / "refs" / "01.jpg"])
        self.assertFalse(heroes.done(asset))
        self.step(heroes, asset)  # relance : seule l'image manquante est redemandée
        self.assertEqual([len(p) for p in self.prompts], [3, 1])
        self.assertIn("Épée à énergie 2.", self.prompts[1][0])

        with self.answer({"number": 9}, {}, {"subject": "une hache"}, {"number": 6}):  # réponses refusées, nouveau sujet, puis choix dans la 2e série
            self.step(pick, asset)
        self.assertIn("une hache 4.", self.prompts[2][0])
        request = json.loads((asset / "request.json").read_text())
        self.assertEqual((request["subject"], request["series"], request["chosen"]), ("une hache", 2, 6))
        self.assertEqual(len(list((asset / "proposals").glob("*.png"))), 5)
        self.assertTrue(all(step.done(asset) for step in (ideas, heroes, pick)))  # malgré l'image oubliée

        (asset / "hero_cut.png").touch()
        (asset / "hero.png").unlink()  # pour rechoisir
        with self.answer({"subject": ""}, {"number": 1}):
            self.step(pick, asset)
        self.assertEqual([len(p) for p in self.prompts], [3, 1, 3, 3])  # l'image oubliée n'est pas redemandée
        self.assertTrue((asset / "hero.png").is_file())
        self.assertFalse((asset / "hero_cut.png").exists())

        before = (asset / "request.json").read_text()
        self.assertEqual(pipeline.create([wanted, wanted]), [asset])  # déjà demandé : repris sans rien changer
        self.assertEqual((asset / "request.json").read_text(), before)

    def test_heros_depose_a_la_main(self):
        asset = config.ASSETS_DIR / "coffre"
        asset.mkdir(parents=True)
        (asset / "hero_cut.png").touch()
        self.assertEqual(pipeline.create([{"subject": "coffre", "references": []}]), [asset])
        self.assertTrue(all(step.done(asset) for step in pipeline.STEPS[:4]))
        with self.assertRaisesRegex(ValueError, "à la main"):
            pipeline.reset(asset, 0)
        self.assertTrue((asset / "hero_cut.png").exists())

    def test_reset(self):
        """Refaire une étape archive ses résultats et ceux des suivantes, jamais ceux d'avant."""
        asset = config.ASSETS_DIR / "coffre"
        everything = [name for names in pipeline.PRODUCTS for name in names]

        def fill():
            for name in everything:
                (asset / name).mkdir(parents=True, exist_ok=True)
        fill()
        (asset / "request.json").write_text(json.dumps({"subject": "coffre", "proposals": 2, "series": 3, "chosen": 5}))
        with patch.object(trellis, "archive_remote") as remote:
            pipeline.reset(asset, 2)
            remote.assert_not_called()
            self.assertEqual({p.name for p in (asset / "archives" / "reprise_01").iterdir()}, {"views", "rebuild.tmp", "rebuild"})
            self.assertTrue((asset / "trellis").exists())
            fill()
            remote.side_effect = RuntimeError("Drive")
            with self.assertRaises(RuntimeError):
                pipeline.reset(asset, 0)
            self.assertTrue(all((asset / name).exists() for name in everything))  # Drive injoignable : rien n'a bougé
            remote.side_effect = None
            with patch.object(config, "PROPOSALS", 7), patch.object(config, "IMAGE_MODEL", "Nano Banana 2.1"):
                pipeline.reset(asset, 0)
        self.assertEqual({p.name for p in (asset / "archives" / "reprise_02").iterdir()}, set(everything) | {"request.json"})
        self.assertEqual(json.loads((asset / "archives/reprise_02/request.json").read_text())["chosen"], 5)
        self.assertEqual(json.loads((asset / "request.json").read_text()),
                         {"subject": "coffre", "proposals": 7, "series": 1, "image_model": "Nano Banana 2.1"})


if __name__ == "__main__":
    unittest.main()
