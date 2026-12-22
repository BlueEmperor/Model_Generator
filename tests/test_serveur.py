"""Le serveur et la vraie page, avec une fausse pipeline : uv run python -m unittest tests.test_serveur"""

import io
import json
import os
import pty
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright

import config
import projects
import server
from state import card, load_json

# La vraie pipeline, avec de fausses étapes : quatre images par série (Flow oublie la 3), puis chaque question à son tour.
# Le brut calcule 60 s, sauf si le dossier de l'objet contient « vite », « panne » ou « sans_brut ».
FAKE = '''
import json, subprocess, sys, time
from multiprocessing.connection import Connection
from pathlib import Path
sys.path.insert(0, {root!r})
import link, pipeline
from PIL import Image, ImageDraw
from state import load_json
from steps import clay, cutout, grid, heroes, ideas, rebuild, trellis, views
def refused(*_, **__): raise AssertionError("un test ne lance aucun programme")
subprocess.Popen = refused  # jamais les vrais agy, Flow, Colab ou rclone
for step in sum(pipeline.STEPS, []):
    if step.__name__ not in ("steps.pick", "steps.pick_views"):  # elles ne font que poser une question
        step.run = refused

def picture(path, color):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(image).rectangle((16, 16, 48, 48), color)
    image.save(path)

def ideas_run(assets):
    for a in assets:
        (a / "ideas.json").write_text(json.dumps([{{"title": f"Idée <b>{{n}}</b>"}} for n in range(1, 99)]))

def heroes_run(assets):
    for a in assets:
        request = load_json(a / "request.json")
        for n in (1, 2, 4):
            picture(a / "proposals" / f"{{request['proposals'] * (request['series'] - 1) + n:02d}}.png", "red")

def cutout_run(assets):
    for a in assets:
        (a / "hero_cut.png").write_bytes((a / "hero.png").read_bytes())

def trellis_run(assets):
    link.task(2)
    link.ask("drive", url="https://accounts.google.com/accord")
    link.task(3)
    if (assets[0] / "panne").exists():
        raise RuntimeError("Panne simulée")
    if (assets[0] / "sans_brut").exists():
        return link.event("Colab", "Pas de raw.glb", assets[0], "error")
    link.event("Colab", "TRELLIS.2 calcule")
    if not (assets[0] / "vite").exists():
        time.sleep(60)
    for a in assets:
        (a / "trellis" / "trellis2_1024").mkdir(parents=True)
        (a / "trellis" / "trellis2_1024" / "raw.glb").touch()

def clay_run(assets):
    for a in assets:
        for view in views.CAMERAS:
            picture(a / "views" / f"clay_{{view}}.png", "gray")
        view = link.ask("front", a)["view"]
        (a / "views" / "cameras.json").write_text(json.dumps({{"turn": clay.TURNS[view]}}))

def paint(todo):
    for a, wanted in todo.items():
        for view in wanted:
            picture(views._next_attempt(a, view), "red")

def grid_run(assets):
    for a in assets:
        for view in views.CAMERAS:
            for name in (view, f"clay_{{view}}"):
                picture(a / "views" / "grid" / f"{{name}}.png", "red")

def rebuild_run(assets):
    for a in assets:
        folder = a / "rebuild" / "passes" / "001"
        picture(folder / "render_hero.png", "red")
        (folder / "build.py").touch()
        (folder / "measures.json").write_text(json.dumps({{"silhouettes": {{"hero": 0.9}}, "triangles": 12, "pieces_non_etanches": {{}}}}))
        (a / "rebuild" / "model.glb").write_bytes(b"glTF")

ideas.run, heroes.run, cutout.run, trellis.run, clay.run = ideas_run, heroes_run, cutout_run, trellis_run, clay_run
views.paint, views.run = paint, lambda assets: paint({{a: list(views.CAMERAS) for a in assets}})
grid.run, rebuild.run = grid_run, rebuild_run
link.channel = Connection(int(sys.argv[1]))
assets = [Path(p) for p in sys.argv[2:]]
try:
    pipeline.run(assets)
except KeyboardInterrupt:
    (assets[0] / "gpu_rendu").touch()
    sys.exit(130)
except Exception as error:
    link.event("Pipeline", str(error), level="error")
    sys.exit(1)
'''


SLOW = '''
import sys, threading, time
sys.path.insert(0, {root!r})
from pathlib import Path
import pipeline
threading.Thread(target=pipeline._stop_with_server, daemon=True).start()
asset = Path(sys.argv[2])
try:
    (asset / "debut").touch()
    time.sleep(30)
except KeyboardInterrupt:
    (asset / "rendu").touch()
'''
SERVER = '''
import sys
sys.path.insert(0, {root!r})
from pathlib import Path
import config, server
server.webbrowser.open = lambda *_: None
config.PORT = 0
server.PIPELINE = [sys.executable, {slow!r}]
server.job.start([Path({asset!r})])
server.serve()
'''


class Serveur(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "fausse.py").write_text(FAKE.format(root=str(config.ROOT)))
        self.job = server.Job()
        self.saved = dict(vars(config))  # `settings.write` modifie config
        self.addCleanup(lambda: vars(config).update(self.saved))
        vars(config).update(AGENT="codex", AGENT_MODEL="gpt-6.3-astra", AGENT_EFFORT="high")  # pas les réglages de l'utilisateur
        for target in (
            patch.object(config, "PROJECTS_DIR", root / "projets"),
            patch.object(config, "PROJECTS_FILE", root / "projets.json"),
            patch.object(config, "SETTINGS_FILE", root / "reglages.json"),
            patch.object(server, "PIPELINE", [sys.executable, str(root / "fausse.py")]),
            patch.object(server, "job", self.job),
            patch("services.limits.read", self.limits),
        ):
            target.start()
            self.addCleanup(target.stop)
        self.folder = root
        self.project = projects.create("Forge")
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.addCleanup(self.job.stop)

    def limits(self, agent):  # jamais les vrais CLI dans les tests
        if agent == "claude":
            raise RuntimeError("déconnecté")
        return [{"name": "Semaine", "used": 59, "reset": None}]

    def post(self, order, headers={}, **content):
        request = urllib.request.Request(self.url + "send/" + order, json.dumps(content).encode(), {"Content-Type": "application/json"} | headers)
        try:
            with urllib.request.urlopen(request) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return json.load(error) if error.headers.get_content_type() == "application/json" else {"code": error.code}

    def get(self, path):
        with urllib.request.urlopen(self.url + path) as response:
            return response.read()

    def data(self, slug=""):
        return json.loads(self.get("data?asset=" + slug))

    def shown(self, asset):
        return self.data(asset.name)["asset"]

    def wait(self, condition):
        deadline = time.monotonic() + 15
        while not condition():
            self.assertLess(time.monotonic(), deadline, list(self.job.events))
            time.sleep(0.05)

    def create(self, *names):
        """Des objets décrits, prêts à démarrer."""
        self.assertEqual(self.post("create", project=self.project, objects=[{"name": name, "references": []} for name in names]).keys(), {"asset"})
        created = projects.assets_in(projects.roots()[self.project])[-len(names):]
        for asset, name in zip(created, names):
            self.order("edit", asset, changes={"description": f"un objet, {name}"})
        return created

    def order(self, name, asset, **content):
        """Comme la page : avec le projet et le numéro d'exécution affichés."""
        return self.post(name, project=self.project, asset=asset.name, run=card(asset)["run"], **content)

    def question(self, asset):
        step = next((s for s in self.shown(asset)["steps"] if s["status"] == "waiting"), {})
        return step.get("question")

    def test_parcours(self):
        self.assertIsNone(self.data()["asset"])
        coffre, epee = self.create("Coffre", "Épée")
        self.assertFalse(self.job.running)  # créer et décrire ne lancent rien
        self.assertFalse((coffre / "request.json").exists())
        server._launch([coffre, epee])  # un lot : la page le fera au lot 3
        self.wait(lambda: self.question(coffre) == "hero")
        self.assertIn("en cours", self.order("resume", epee)["error"])
        data = self.data(coffre.name)
        self.assertEqual([hero["number"] for hero in data["asset"]["heroes"]], [1, 2, 4])
        self.assertEqual([a["steps"][0]["status"] for a in data["assets"]], ["waiting", "running"])
        self.assertIn("plus de réponse", self.order("drive", coffre)["error"])  # pas la question posée
        self.assertEqual(self.order("hero", coffre, number=4), {})
        self.wait(lambda: self.question(epee))
        self.assertIsNone(self.question(coffre))
        self.assertIn("en cours", self.order("hero", coffre, number=1)["error"])  # déjà choisi : il faut d'abord arrêter
        self.assertEqual(self.order("hero", epee, number=1), {})
        self.wait(lambda: self.question(coffre) == "drive")
        [other] = self.create("Hache")
        self.assertIn("pas en cours", self.order("stop", other)["error"])  # un onglet en retard n'arrête pas les autres
        self.assertIn("en cours", self.post("open", path=str(self.folder), copy="clone")["error"])
        step = self.shown(coffre)["steps"][1]
        self.assertEqual((step["finished"], step["url"]), (2, "https://accounts.google.com/accord"))

        self.order("drive", epee)  # l'accord vaut pour tous les objets
        self.wait(lambda: self.shown(coffre)["steps"][1]["finished"] == 3)
        self.assertEqual(self.order("stop", coffre), {})
        self.assertTrue((coffre / "gpu_rendu").exists())  # elle a eu le temps de finir proprement
        self.assertEqual(self.shown(coffre)["steps"][1]["status"], "stopped")

        old = card(coffre)["run"]
        self.assertEqual(self.order("hero", coffre, number=2), {})  # nouveau héros : l'ancien est archivé
        self.assertTrue((coffre / "archives" / "reprise_01" / "hero.png").exists())
        self.assertEqual(card(coffre)["version"], 2)
        self.wait(lambda: self.question(coffre))
        self.assertEqual(self.shown(coffre)["run"]["hero"], 2)
        for stale in ({"run": old}, {"project": "autre"}):  # un onglet resté sur l'état d'avant
            self.assertIn("a changé", self.post("stop", asset=coffre.name, **stale)["error"])
        self.assertTrue(self.job.running)

    def test_images_de_deux_objets(self):
        """Chaque objet donne ses propres adresses, et elles mènent à ses images."""
        pictures = {}
        for asset, color in zip(self.create("Coffre", "Coffre"), ("red", "blue")):
            Image.new("RGB", (8, 8), color).save(asset / "hero_cut.png")
            pictures[color] = self.shown(asset)["media"]["hero"]
        self.assertEqual([a["media"]["hero"] for a in self.data()["assets"]], list(pictures.values()))
        for color, url in pictures.items():
            with Image.open(io.BytesIO(self.get(url))) as image:
                r, _, b = image.convert("RGB").getpixel((4, 4))
            self.assertEqual("red" if r > b else "blue", color)

    def test_demarrer(self):
        self.post("create", project=self.project, objects=[{"name": "Coffre", "references": []}])
        [asset] = projects.assets_in(projects.roots()[self.project])
        self.assertIn("pas prête", self.order("start", asset, step=0)["error"])  # brouillon
        self.order("edit", asset, changes={"description": "un coffre"})
        self.order("settings", asset, changes={"count": 6})
        self.assertIn("pas prête", self.order("start", asset, step=1)["error"])
        self.assertEqual(self.order("start", asset, step=0), {})
        self.wait(lambda: self.question(asset))
        self.assertEqual((load_json(asset / "request.json")["proposals"], config.PROPOSALS), (6, 6))  # utilisé, donc proposé au prochain objet
        self.assertEqual(self.order("series", asset, description="une malle"), {})
        self.wait(lambda: self.question(asset))
        self.assertEqual((card(asset)["description"], load_json(asset / "request.json")["subject"]), ("une malle",) * 2)
        self.order("stop", asset)

        by_hand, draft = self.create("Canon", "Brouillon")
        Image.new("RGBA", (8, 8)).save(by_hand / "hero_cut.png")
        self.order("edit", draft, changes={"description": ""})
        for refused, step in ((by_hand, 0), (draft, 0), (draft, 1)):
            before = card(refused)
            self.assertIn("error", self.order("rerun", refused, step=step, settings={"count": 5}))
            self.assertEqual(card(refused), before)  # refusé : rien n'est enregistré non plus

        self.assertIn("inconnu", self.order("rerun", asset, step=0, settings={"x": 1})["error"])
        self.assertTrue((asset / "ideas.json").exists())  # refusé : rien n'est archivé
        self.assertEqual(self.order("rerun", asset, step=0, settings={"count": 2}), {})
        self.wait(lambda: self.question(asset))
        self.assertEqual(load_json(asset / "archives/reprise_01/request.json")["proposals"], 6)
        request = load_json(asset / "request.json")
        self.assertEqual((request["proposals"], request["series"], request["subject"]), (2, 1, "une malle"))

    def test_projets(self):
        """Créer, ouvrir, choisir : la page retrouve la dernière sélection."""
        [coffre] = self.create("Coffre")
        ruins = self.post("project", name="Ruines")["project"]
        self.assertEqual((self.data()["project"], self.data()["asset"]), (ruins, None))
        self.assertIn("existe déjà", self.post("project", name="Ruines")["error"])
        self.post("select", project=self.project, asset=coffre.name)
        self.assertEqual(self.data()["asset"]["slug"], coffre.name)
        self.assertIn("error", self.post("select", project=ruins, asset=coffre.name))
        self.assertIn("changé de place", self.post("create", project="absent", objects=[])["error"])

        root = projects.roots()[self.project]
        self.assertEqual(self.post("project", project=self.project, path=str(root), output="~/Modèles"), {})
        self.assertEqual(self.data()["projects"][0]["output"], str(Path.home() / "Modèles"))
        self.assertIn("chemin complet", self.post("project", project=self.project, output="relatif")["error"])
        for wrong in (coffre / "objet.json", "/proc/nulle/part"):
            self.assertIn("Impossible", self.post("project", project=self.project, output=str(wrong))["error"])
        self.assertIn("déplace", self.post("project", project=self.project, path="/ailleurs", output="")["error"])
        moved = root.with_name("Ailleurs")
        root.rename(moved)
        self.assertEqual(self.data()["assets"], [])
        self.assertEqual(self.post("open", path=str(moved)), {"project": self.project})
        self.assertEqual(self.data()["asset"]["slug"], coffre.name)

        self.order("auto", moved / "objets" / coffre.name, step=2, enabled=False)
        self.assertEqual(self.data()["asset"]["auto"], [False, True, False, True])
        self.assertIn("error", self.order("auto", moved / "objets" / coffre.name, step=0, enabled=True))

    def test_repartir_d_une_passe(self):
        """Refusé tant qu'un autre objet calcule, sans le toucher."""
        coffre, epee = self.create("Coffre", "Épée")
        folder = coffre / "rebuild" / "passes" / "001"
        folder.mkdir(parents=True)
        (folder / "build.py").touch()
        (folder / "measures.json").write_text(json.dumps({"silhouettes": {"hero": 0.9}, "triangles": 12, "pieces_non_etanches": {}}))
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee))
        self.assertIn("n'existe pas", self.order("restart", coffre, **{"pass": 2, "message": ""})["error"])
        for name, content in (("restart", {"pass": 1, "message": ""}), ("rerun", {"step": 3, "settings": {"count": 1}}), ("start", {"step": 0})):
            self.assertIn("en cours sur « Épée »", self.order(name, coffre, **content)["error"])
        self.assertEqual((self.job.assets, card(coffre)["version"], card(coffre)["settings"]["PROPOSALS"]), ([epee], 1, config.PROPOSALS))
        self.order("stop", epee)
        self.assertEqual(self.order("restart", coffre, **{"pass": 1, "message": "Affine"}), {})
        self.assertEqual(self.job.assets, [coffre])
        self.assertIn("Affine", (coffre / "rebuild" / "reprise.md").read_text())
        self.assertEqual((card(coffre)["version"], card(epee)["version"]), (2, 1))

    def test_auto(self):
        """Une étape sans Auto attend, même coupé pendant celle d'avant. Le réactiver ne lance rien, et l'étape demandée part toujours."""
        [asset] = self.create("Coffre")
        (asset / "vite").touch()
        steps = lambda: [s["status"] for s in self.shown(asset)["steps"]]
        self.order("start", asset, step=0)
        self.wait(lambda: self.question(asset) == "hero")
        self.order("auto", asset, step=1, enabled=False)
        self.order("hero", asset, number=1)
        self.wait(lambda: steps() == ["done", "ready", "blocked", "blocked"])
        self.assertEqual(self.order("auto", asset, step=2, enabled=False), {})
        self.assertEqual(self.order("start", asset, step=1), {})  # la fin de la pipeline d'avant est attendue
        self.wait(lambda: self.question(asset) == "drive")
        self.order("drive", asset)
        self.wait(lambda: steps() == ["done", "done", "ready", "blocked"])
        self.wait(lambda: not self.job.running)
        self.order("auto", asset, step=2, enabled=True)
        self.assertEqual((steps()[2], self.job.running), ("ready", False))
        self.assertNotIn("AGENT", card(asset)["used"])

        [broken] = self.create("Canon")
        (broken / "sans_brut").touch()
        self.order("start", broken, step=0)
        self.wait(lambda: self.question(broken) == "hero")
        self.order("hero", broken, number=1)
        self.wait(lambda: self.question(broken) == "drive")
        self.order("drive", broken)
        self.wait(lambda: not self.job.running)
        self.assertEqual((self.shown(broken)["steps"][1]["message"], self.job.step), ("Pas de raw.glb", "trellis"))  # rien n'est tenté après

    def test_erreur(self):
        [asset] = self.create("coffre")
        (asset / "panne").touch()
        self.order("start", asset, step=0)
        self.wait(lambda: self.job.question)
        self.order("hero", asset, number=1)
        self.wait(lambda: self.job.question and self.job.question["name"] == "drive")
        self.order("drive", asset)
        self.wait(lambda: not self.job.running)
        step = self.shown(asset)["steps"][1]
        self.assertEqual((step["status"], step["message"]), ("error", "Panne simulée"))
        self.order("resume", asset)
        self.wait(lambda: self.job.question)
        self.assertEqual(self.shown(asset)["steps"][1]["status"], "waiting")

    def test_reglages(self):
        """Ceux de la machine ; ceux des objets sont dans test_projets."""
        self.assertEqual(self.post("machine", changes={"port": 9333, "retry": 20}), {})
        saved = load_json(config.SETTINGS_FILE)
        self.assertEqual((saved["CHROME_PORT"], saved["GPU_RETRY_S"]), (9333, 20))
        for wrong in ({"port": 0}, {"blender": "absent"}, {"profile": "relatif"}, {"retry": 5, "wait": "x"}, {"count": 3}):
            self.assertIn("error", self.post("machine", changes=wrong), wrong)
        self.assertEqual(load_json(config.SETTINGS_FILE), saved)
        self.assertEqual(self.data()["machine"]["port"], 9333)

    def test_echec_d_un_seul_objet(self):
        """Il est signalé tout de suite, sans attendre la fin des autres, et un ancien message ne revient pas ensuite."""
        coffre, epee = self.create("coffre", "épée")
        server._launch([coffre, epee])
        self.wait(lambda: self.job.question)
        self.job.failed.add(coffre.name)
        self.job.record("Colab", "Pas de raw.glb", coffre.name, "error")
        self.assertEqual([a["steps"][0]["status"] for a in self.data()["assets"]], ["error", "running"])
        self.assertEqual(self.shown(coffre)["steps"][0]["message"], "Pas de raw.glb")
        self.assertNotIn("raw.glb", json.dumps(self.shown(epee)["events"]))
        self.order("stop", coffre)
        self.order("resume", coffre)
        self.assertNotIn("raw.glb", json.dumps(self.shown(coffre)["steps"]))

    def test_terminal_ferme(self):
        """Fermer le terminal, ou tuer le serveur, arrête la pipeline : elle ne continue pas seule à occuper le GPU."""
        for how in (signal.SIGHUP, signal.SIGKILL):
            with self.subTest(how):
                root = Path(tempfile.mkdtemp(dir=self.folder))
                asset = root / "objet"
                asset.mkdir()
                (root / "pipeline_lente.py").write_text(SLOW.format(root=str(config.ROOT)))
                (root / "serveur.py").write_text(SERVER.format(root=str(config.ROOT), slow=str(root / "pipeline_lente.py"), asset=str(asset)))
                master, slave = pty.openpty()
                process = subprocess.Popen([sys.executable, str(root / "serveur.py")], stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
                os.close(slave)
                self.wait((asset / "debut").exists)
                time.sleep(0.5)  # le temps que `serve` pose ses signaux
                os.close(master)
                process.send_signal(how)
                process.wait(15)
                self.wait((asset / "rendu").exists)

    def test_refus(self):
        """Une autre page web ne peut ni lire ni commander, et aucun fichier hors des images prévues n'est servi."""
        [asset] = self.create("coffre")
        (asset / "refs").mkdir()
        self.assertEqual(self.post("machine", {"Host": "pirate.example"}, changes={}), {"code": 403})
        self.assertEqual(self.post("machine", {"Content-Type": "text/plain"}, changes={}), {"code": 400})
        self.assertFalse(config.SETTINGS_FILE.exists())
        self.assertIn("n'existe pas", self.post("stop", asset="../..")["error"])
        self.assertIn("error", self.post("inconnu", asset=asset.name))
        for path in (f"files/{asset.name}/..%2Fobjet.json", f"files/{asset.name}/ref-..%2Fobjet.json", "files/../x", f"model/{asset.name}", "../config.py", "%2e%2e/config.py", "files/absent/p1"):
            with self.assertRaises(urllib.error.HTTPError) as refused:
                self.get(path)
            self.assertEqual(refused.exception.code, 404, path)
            refused.exception.close()

    def test_page(self):
        """Dans un vrai Chrome : préparer, fermer, rouvrir, exécuter, arrêter et reprendre un objet, sans toucher aux autres."""
        reference = self.folder / "ref.png"
        Image.new("RGB", (8, 8), "blue").save(reference)
        root = projects.roots()[self.project]
        (root / "objets").rename(root / "ailleurs")  # aucun projet utilisable au premier lancement
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            errors = []

            def visit():
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.set_default_timeout(10_000)
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(self.url)
                return page

            def pill(text):
                expect(page.locator(".stage.live .pill")).to_have_text(text, timeout=15_000)

            def answer(*clicks):
                page.click(".live [data-a=answer]")
                for action in clicks:
                    page.click(f"dialog [data-a={action}]")

            page = visit()
            for screen in ("atelier", "pipeline"):
                page.evaluate("name => location.hash = name", screen)
                expect(page.locator("main")).to_contain_text("Ton premier projet")
            (root / "ailleurs").rename(root / "objets")
            expect(page.locator("main")).to_contain_text("Ton premier objet")

            # Préparer : création multiple avec une référence, description, réglage, Auto. Rien ne se lance.
            page.click("main [data-a=new]")
            names = page.locator("dialog [name=subject]")
            names.first.fill("Coffre")
            page.click("[data-a=addObject]")
            names.last.fill("Épée")
            page.locator(".object [type=file]").first.set_input_files(reference)
            page.locator("dialog .primary").dispatch_event("click")
            expect(page.locator("h1")).to_have_text("Coffre")
            coffre, epee = projects.assets_in(root)
            expect(page.locator(".refEditor img")).to_have_count(1)
            self.assertTrue(page.is_disabled("[data-a=start-0]"))
            page.locator("[name=description]").press_sequentially("Un coffre <b>en chêne</b> ")
            expect(page.locator("#saveStatus")).to_have_text("Enregistré")
            self.assertEqual(page.input_value("[name=description]"), "Un coffre <b>en chêne</b> ")  # l'espace en cours de frappe reste
            page.set_input_files("#refs", reference)
            expect(page.locator(".refEditor img")).to_have_count(2)
            page.click("[data-a=settings-0]")
            page.fill("[name=count]", "5")
            page.press("[name=count]", "Tab")
            page.click("[data-a=auto-1]")
            expect(page.locator("[data-a=auto-1]")).to_have_attribute("aria-checked", "false")
            for hidden in ("selection", "trash", "mode-0"):  # pas encore côté serveur
                self.assertEqual(page.locator(f"[data-a={hidden}]").count(), 0)
            page.click(f"[data-a=select-{epee.name}]")
            expect(page.locator("h1")).to_have_text("Épée")
            self.assertEqual(page.input_value("[name=description]"), "")
            page.fill("[name=description]", "Une épée")
            page.click(f"[data-a=select-{coffre.name}]")
            expect(page.locator("h1")).to_have_text("Coffre")
            # Une saisie non validée survit aux lectures du serveur ; un nouvel objet s'affiche même au milieu d'un geste.
            page.fill("[name=count]", "7")
            projects.update(epee, version=2)
            page.wait_for_timeout(1300)
            self.assertEqual((page.input_value("[name=count]"), card(coffre)["settings"]["PROPOSALS"]), ("7", 5))
            page.fill("[name=count]", "5")
            page.click("#model")
            page.evaluate("slug => { select = selectObject(slug); gesture = true }", epee.name)
            expect(page.locator("h1")).to_have_text("Épée")
            page.evaluate("gesture = false")
            self.assertEqual(page.input_value("[name=description]"), "Une épée")
            page.click(f"[data-a=select-{coffre.name}]")
            expect(page.locator("h1")).to_have_text("Coffre")
            page.set_viewport_size({"width": 390, "height": 800})
            page.click(".drawerButton")
            page.click(f"[data-a=select-{coffre.name}]")  # déjà affiché : le tiroir se ferme quand même
            expect(page.locator(".library.open")).to_have_count(0)
            page.set_viewport_size({"width": 1440, "height": 900})
            self.assertFalse(self.job.running)
            untouched = (epee / "objet.json").read_bytes()

            # Fermer, rouvrir : tout est retrouvé.
            page.close()
            page = visit()
            expect(page.locator("h1")).to_have_text("Coffre")
            self.assertEqual(page.input_value("[name=description]"), "Un coffre <b>en chêne</b>")
            expect(page.locator(".refEditor img")).to_have_count(2)
            self.assertTrue(page.evaluate("[...document.images].every(i => i.naturalWidth)"))

            # Exécuter jusqu'à l'étape sans Auto.
            page.click("[data-a=start-0]")
            pill("À valider")
            self.assertTrue(page.title().startswith("À toi"))
            self.assertEqual(load_json(coffre / "request.json")["proposals"], 5)
            page.click(f"[data-a=select-{epee.name}]")
            page.click("[data-a=start-0]")
            expect(page.locator("#toast")).to_contain_text("en cours sur « Coffre »")
            page.evaluate("location.hash = 'suivi'")
            page.click(f"[data-a=decide-{coffre.name}]")
            expect(page.locator("dialog")).to_contain_text("Idée <b>4</b>")  # affiché tel quel
            page.click("dialog [data-a=pick-1]")
            page.click("dialog [data-a=pick-4]")
            self.assertEqual(page.evaluate("[...panels().selected]"), [4])  # un seul, sans variantes
            page.click("dialog [data-a=keep]")
            page.evaluate("location.hash = 'pipeline'")
            pill("Prête")
            self.assertEqual(page.evaluate("liveStep()"), 1)

            # Arrêter pendant le calcul, puis reprendre.
            page.click("[data-a=start-1]")
            pill("À valider")
            answer()
            self.assertEqual(page.get_attribute("dialog a", "href"), "https://accounts.google.com/accord")
            page.click("dialog [data-a=reply-drive]")
            pill("En cours")
            expect(page.locator("footer")).to_contain_text("TRELLIS.2 calcule")
            page.click(".live [data-a=stop]")
            page.click("dialog [data-a=halt]")
            pill("Arrêtée")
            self.assertTrue((coffre / "gpu_rendu").exists())
            (coffre / "vite").touch()
            page.click(".live [data-a=resume]")
            pill("À valider")
            answer("reply-drive")
            expect(page.locator("#step2.live .pill")).to_have_text("À valider")
            answer("face-left", "front")
            expect(page.locator(".live .notice")).to_contain_text("Garde celles")
            answer("redo-top", "views")
            page.wait_for_function("data.asset.views.find(v => v.id === 'top').attempts.length === 2")
            answer("views")
            expect(page.locator(".progress")).to_contain_text("4 / 4")
            self.assertEqual(load_json(coffre / "views/cameras.json")["turn"], -90)
            self.assertEqual((epee / "objet.json").read_bytes(), untouched)

            # Les réglages d'une étape finie sont ceux qui ont servi, et un autre héros archive la suite.
            page.click("[data-a=expand-3] >> nth=0") if not page.is_visible("#step3 .detail") else None
            page.click("[data-a=settings-3]")
            expect(page.locator("#step3 .settingsGrid")).to_contain_text("GPT-6.3 Astra")
            page.click("#step3 .limits summary")
            expect(page.locator(".quotas")).to_contain_text("59 %")
            self.assertTrue(page.evaluate("$('.limits').open"))  # redessiner ne la referme pas
            page.click("[data-a=gallery] >> nth=0")
            page.click("dialog [data-a=pick-2]")
            page.click("dialog [data-a=keep]")
            self.assertIn("Reconstruction", page.inner_text(".affected"))
            page.click("dialog [data-a=replace]")
            pill("Prête")
            self.assertEqual(page.evaluate("[data.asset.run.hero, data.asset.passes.length]"), [2, 0])
            self.assertTrue((coffre / "archives/reprise_01/rebuild/model.glb").is_file())

            # Ouvrir la copie d'un projet toujours en place : la page demande quoi en faire.
            copy = root.with_name("Copie")
            shutil.copytree(root, copy)
            page.click("[data-a=projects]")
            page.click("dialog [data-a=openFolder]")
            page.fill("dialog [name=path]", str(root / "absent"))
            page.click("dialog .primary")
            expect(page.locator("#toast")).to_contain_text("n'est pas un projet")
            page.fill("dialog [name=path]", str(copy))  # la fenêtre est restée ouverte
            page.click("dialog .primary")
            expect(page.locator("dialog")).to_contain_text(str(root))
            page.click("dialog .primary")
            expect(page.locator("dialog")).to_be_hidden()
            self.assertEqual(len(projects.roots()), 2)
            expect(page.locator(".objectRow")).to_have_count(2)
            self.assertNotEqual(page.evaluate("data.project"), self.project)

            for screen in ("suivi", "atelier", "pipeline"):
                page.evaluate("name => location.hash = name", screen)
                expect(page.locator("nav [aria-current]")).to_contain_text(screen.capitalize())

            # Un réglage refusé reprend sa valeur ; une saisie faite sans serveur n'est pas perdue.
            page.click("[data-a=services]")
            self.assertEqual(page.input_value("dialog [name=agy]"), config.AGY)
            page.fill("dialog [name=blender]", "absent")
            page.press("dialog [name=blender]", "Tab")
            expect(page.locator("#toast")).to_contain_text("introuvable")
            expect(page.locator("dialog [name=blender]")).to_have_value(config.BLENDER)
            page.click("dialog [data-a=close] >> nth=0")
            page.click(".objectRow >> nth=1 >> .asset")
            expect(page.locator("h1")).to_have_text("Épée")
            port = self.http.server_port
            self.http.shutdown()
            self.http.server_close()
            page.fill("[name=description]", "Une épée courte")
            expect(page.locator("footer")).to_contain_text("ne répond pas")
            self.http = ThreadingHTTPServer(("127.0.0.1", port), server.Handler)
            threading.Thread(target=self.http.serve_forever, daemon=True).start()
            self.addCleanup(self.http.server_close)
            self.addCleanup(self.http.shutdown)
            expect(page.locator("#saveStatus")).to_have_text("Enregistré")
            self.assertEqual(card(projects.assets_in(copy)[1])["description"], "Une épée courte")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
