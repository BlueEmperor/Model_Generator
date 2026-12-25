"""Étape 1 sans réseau : uv run tests/lancer.py etape1"""

import base64
import io
import json
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import config
import link
import pipeline
import projects
import settings
import state
from services import flow
from state import card
from steps import cutout, heroes, ideas, pick

REAL_OPEN_PAGE, PRINT = flow.open_page, print  # remplacés dans tous les tests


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
            patch.object(config, "PROJECTS_DIR", self.root / "projets"),
            patch.object(config, "PROJECTS_FILE", self.root / "projets.json"),
            patch.object(ideas, "_ask", fake_ask),
            patch.object(flow, "open_page", lambda: nullcontext()),
            patch.object(flow, "generate", self.fake_generate),
            patch("builtins.print"),
        ):
            target.start()
            self.addCleanup(target.stop)
        id = projects.create("Essai")
        self.project = projects.roots()[id]

    def fake_generate(self, page, requests, models):
        self.assertEqual(models, config.IMAGE_MODELS[1:])  # le modèle choisi, puis les replis
        prompts = [prompt for prompt, _ in requests]
        self.references = requests[0][1]
        self.prompts.append(prompts)
        for n in reversed(range(len(prompts))):  # dans le désordre
            if len(self.prompts) in (1, 3) and n == 1:
                continue  # Flow oublie une image
            yield n, Image.new("RGB", (8, 8), "red"), models[-1], prompts[n]

    def step(self, step, asset):
        if not step.done(asset):
            step.run([asset])

    def test_parcours(self):
        content = io.BytesIO()
        Image.new("RGB", (8, 8)).save(content, "JPEG")
        reference = "data:image/jpeg;base64," + base64.b64encode(content.getvalue()).decode()
        wanted = {"name": " Épée ", "references": [{"name": "vue.jpg", "url": reference}]}
        with self.assertRaisesRegex(ValueError, "« x »"):
            projects.create_assets(self.project, [wanted, {"name": "hache", "references": [{"name": "x", "url": "data:image/png;base64,AAAA"}]}], {})
        self.assertEqual(projects.assets_in(self.project), [])  # une image refusée : rien n'est créé
        [asset] = projects.create_assets(self.project, [wanted], settings.latest() | {"PROPOSALS": 3, "IMAGE_MODEL": config.IMAGE_MODELS[1]})
        self.assertRegex(asset.name, "^epee-[0-9a-f]{6}$")
        self.assertFalse(ideas.done(asset) or pick.done(asset))  # un brouillon n'a rien de fait
        with self.assertRaisesRegex(ValueError, "Décris"):
            pipeline.prepare(asset)
        projects.edit(asset, {"description": " Épée à énergie "})
        pipeline.prepare(asset)
        [request] = state.series(asset)
        self.assertEqual((request["subject"], request["image_model"], request["proposals"]), ("Épée à énergie", config.IMAGE_MODELS[1], 3))
        projects.edit(asset, {"description": "autre chose", "references": []})  # n'atteint pas la demande déjà partie

        self.step(ideas, asset)
        self.step(heroes, asset)
        self.assertEqual([path.suffix for path in self.references], [".jpg"])
        self.assertTrue(self.references[0].is_file())
        self.assertTrue(heroes.done(asset))  # l'image oubliée ne bloque rien
        (asset / "images.json").unlink()  # comme si la pipeline avait été coupée avant la fin
        self.step(heroes, asset)  # relance : seule l'image manquante est redemandée
        self.assertEqual([len(p) for p in self.prompts], [3, 1])
        self.assertIn("Épée à énergie 2.", self.prompts[1][0])

        with self.assertRaises(link.Waiting):
            self.step(pick, asset)
        projects.update(asset, settings=card(asset)["settings"] | {"PROPOSALS": 4})
        pick.new_series(asset, "une hache", [])
        self.step(ideas, asset)
        self.step(heroes, asset)
        pick.keep(asset, 6)
        self.assertIn("une hache 4.", self.prompts[2][0])
        self.assertEqual(self.references, [])  # retirée entre-temps
        self.assertEqual([(one["subject"], one["first"]) for one in state.series(asset)], [("Épée à énergie", 1), ("une hache", 4)])
        self.assertEqual(len(list((asset / "proposals").glob("*.png"))), 6)
        self.assertTrue(all(step.done(asset) for step in (ideas, heroes, pick)))

        # Une série en plus : le héros reste, et rien de ce qui le suit n'est refait.
        (asset / "hero_cut.png").touch()
        pick.new_series(asset, "un arc", [])
        self.assertFalse(ideas.done(asset))
        self.step(ideas, asset)
        with patch.object(link, "pause") as paused:
            pipeline.run(asset)
        paused.assert_called_once()
        self.assertEqual([len(p) for p in self.prompts], [3, 1, 4, 4])  # l'image oubliée n'est pas redemandée
        self.assertEqual(state.origin(asset)["subject"], "une hache")
        self.assertTrue(all(step.done(asset) for step in pipeline.STEPS[0]))
        pick.keep(asset, 1)
        self.assertEqual(state.origin(asset)["subject"], "Épée à énergie")
        self.assertFalse((asset / "hero_cut.png").exists())

        before = (asset / "request.json").read_text()
        pipeline.prepare(asset)  # déjà demandé : repris sans rien changer
        self.assertEqual((asset / "request.json").read_text(), before)

    def test_prompt_direct(self):
        """Le texte part tel quel, une fois par image, sans Gemini. Chaque image garde son modèle et le message reçu par Flow."""
        [asset] = projects.create_assets(self.project, [{"name": "coffre"}], settings.latest() | {"PROMPT_MODE": "direct", "PROPOSALS": 3, "IMAGE_MODEL": config.IMAGE_MODELS[1]})
        projects.edit(asset, {"description": "a wooden chest,\nwhite background"})
        pipeline.prepare(asset)
        self.assertEqual(pipeline.tool(asset), "Flow")
        self.step(ideas, asset)
        self.step(heroes, asset)
        self.assertEqual(self.prompts, [["a wooden chest,\nwhite background"] * 3])
        self.assertFalse((asset / "ideas.json").exists())
        images = json.loads((asset / "images.json").read_text())
        self.assertEqual((images["1"], images["2"]), ({"model": config.IMAGE_MODELS[-1], "sent": self.prompts[0][0]}, None))  # Flow a oublié la 2
        projects.update(asset, settings=card(asset)["settings"] | {"PROMPT_MODE": "ideas"})
        pick.new_series(asset, "une malle", [])
        self.step(ideas, asset)  # l'idée n° 4 va avec l'image n° 4
        self.step(heroes, asset)
        self.assertIn("une malle 1.", self.prompts[1][0])
        old = {"settings": {"PROPOSALS": 3}}
        with patch.object(config, "PROMPT_MODE", "direct"), patch.object(state, "card", lambda _: old):  # objet d'avant ce réglage
            self.assertEqual(state.setting(asset, "PROMPT_MODE"), "ideas")

    def test_ancienne_demande(self):
        """Une demande d'avant les séries séparées : lue sans être réécrite, et une nouvelle série s'y ajoute."""
        [asset] = projects.create_assets(self.project, [{"name": "coffre"}], {})
        old = {"subject": "un coffre", "references": ["a.png"], "proposals": 2, "series": 2, "image_model": "Nano Banana 2.1", "chosen": 1}
        (asset / "request.json").write_text(json.dumps(old))
        (asset / "ideas.json").write_text(json.dumps(fake_ask("coffre", 4, [])))
        (asset / "hero.png").touch()
        self.assertTrue(all(step.done(asset) for step in (ideas, heroes, pick)))  # même s'il manque des images
        self.assertEqual([(one["first"], one["subject"], len(one["references"])) for one in state.series(asset)], [(1, None, 0), (3, "un coffre", 1)])
        self.assertEqual(json.loads((asset / "request.json").read_text()), old)
        pick.new_series(asset, "une malle", [])
        self.assertEqual([(one["first"], one["subject"]) for one in state.series(asset)], [(1, None), (3, "un coffre"), (5, "une malle")])
        self.assertEqual(json.loads((asset / "request.json").read_text())["chosen"], 1)

    def test_heros_depose_a_la_main(self):
        [asset] = projects.create_assets(self.project, [{"name": "coffre"}], {})
        (asset / "hero_cut.png").touch()
        pipeline.prepare(asset)
        self.assertTrue(all(step.done(asset) for step in pipeline.STEPS[0]))
        with self.assertRaisesRegex(ValueError, "à la main"):
            pipeline.reset(asset, 0)
        self.assertTrue((asset / "hero_cut.png").exists())

    def test_carte_occupee(self):
        """La carte graphique manque de mémoire : le détourage se fait sur le processeur."""
        with patch("builtins.print", PRINT):  # numba, qu'il charge, refuse un faux print
            import rembg  # une seconde : seulement ici, pas dans chaque processus de tests
        from onnxruntime.capi.onnxruntime_pybind11_state import Fail

        [asset] = projects.create_assets(self.project, [{"name": "coffre"}], {})
        Image.new("RGB", (8, 8), "red").save(asset / "hero.png")
        used = []

        def remove(hero, session, only_mask):
            used.append(session[0])
            if session[0].startswith("CUDA"):
                raise Fail("Failed to allocate memory")
            return Image.new("L", hero.size, 255)
        with patch.object(rembg, "new_session", lambda model, providers: providers), patch.object(rembg, "remove", remove):
            cutout.run([asset])
        self.assertEqual(used, ["CUDAExecutionProvider", "CPUExecutionProvider"])
        self.assertTrue(cutout.done(asset))

    def test_reset(self):
        """Refaire une étape archive ses résultats et ceux des suivantes, jamais ceux d'avant."""
        asset = self.root / "coffre"
        everything = [name for names in pipeline.PRODUCTS for name in names]

        def fill():
            for name in everything:
                (asset / name).mkdir(parents=True, exist_ok=True)
        fill()
        with self.assertRaisesRegex(ValueError, "Décris"):
            pipeline.reset(asset, 0)
        (asset / "objet.json").write_text(json.dumps({"description": "un coffre", "used": {"AGENT": "claude"}}))
        pipeline.reset(asset, 2)
        self.assertEqual({p.name for p in (asset / "archives" / "reprise_01").iterdir()}, {"views", "rebuild.tmp", "rebuild", "reglages.json", "origine.json"})
        self.assertTrue((asset / "trellis").exists() and (asset / "drive.json").exists())
        fill()
        (asset / "request.json").rmdir()
        (asset / "request.json").write_text("{}")
        pipeline.reset(asset, 0)
        self.assertEqual({p.name for p in (asset / "archives" / "reprise_02").iterdir()}, {*everything, "reglages.json", "origine.json"})  # la demande aussi : la suivante part de la fiche
        self.assertEqual(json.loads((asset / "archives/reprise_02/reglages.json").read_text()), {"AGENT": "claude"})
        self.assertEqual({p.name for p in asset.iterdir()}, {"archives", "objet.json"})

    def test_onglets_l_un_apres_l_autre(self):
        """Deux objets qui ouvrent un onglet au même instant se prendraient celui de l'autre."""
        opening, most = [], []

        def new_tab(_browser):
            opening.append(1)
            most.append(len(opening))
            time.sleep(0.1)
            opening.pop()
            return MagicMock(), "onglet"

        with patch.object(flow, "signal"), patch.object(flow, "sync_playwright"), patch.object(flow, "_start_chrome"), patch.object(flow, "_new_tab", new_tab):
            threads = [threading.Thread(target=REAL_OPEN_PAGE().__enter__) for _ in range(3)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(most, [1, 1, 1])
