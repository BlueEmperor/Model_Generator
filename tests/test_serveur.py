"""Le serveur et la vraie page, avec une fausse pipeline : uv run python -m unittest tests.test_serveur"""

import io
import json
import os
import pty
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

# Même protocole que pipeline.py, sans aucun service : une série d'idées, le choix du héros, puis l'accord Drive.
FAKE = '''
import json, subprocess, sys, time
from multiprocessing.connection import Connection
from pathlib import Path
sys.path.insert(0, {root!r})
import link
from PIL import Image
from steps import heroes, ideas, pick
def refused(*_, **__): raise AssertionError("un test ne lance aucun programme")
subprocess.Popen = refused  # jamais les vrais agy, Flow, Colab ou rclone
ideas.run = lambda assets: [(a / "ideas.json").write_text(json.dumps([{{"title": str(n)}} for n in range(1, 99)])) for a in assets]
heroes.run = lambda assets: None
link.channel = Connection(int(sys.argv[1]))
assets = [Path(p) for p in sys.argv[2:]]
try:
    for asset in assets:
        if not (asset / "ideas.json").exists():
            link.step("ideas", [asset])
            (asset / "ideas.json").write_text(json.dumps([{{"title": f"Idée <b>{{n}}</b>"}} for n in range(1, 5)]))
            (asset / "proposals").mkdir()
            for n in (1, 2, 4):  # Flow a oublié la 3
                Image.new("RGB", (64, 64), "red").save(asset / "proposals" / f"{{n:02d}}.png")
    if todo := [a for a in assets if not pick.done(a)]:
        link.step("pick", todo)
        pick.run(todo)
    for asset in assets:
        (asset / "hero_cut.png").write_bytes((asset / "hero.png").read_bytes())
    link.step("trellis", assets)
    link.task(2)
    link.ask("drive", url="https://accounts.google.com/accord")
    link.task(3)
    if (assets[0] / "panne").exists():
        raise RuntimeError("Panne simulée")
    link.event("Colab", "TRELLIS.2 calcule")
    time.sleep(60)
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
        """Pendant qu'un autre objet calcule : il est arrêté, puis relancé avec celui-ci."""
        coffre, epee = self.create("Coffre", "Épée")
        folder = coffre / "rebuild" / "passes" / "001"
        folder.mkdir(parents=True)
        (folder / "build.py").touch()
        (folder / "measures.json").write_text(json.dumps({"silhouettes": {"hero": 0.9}, "triangles": 12, "pieces_non_etanches": {}}))
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee))
        self.assertIn("n'existe pas", self.order("restart", coffre, **{"pass": 2, "message": ""})["error"])
        self.assertTrue(self.job.running)
        self.assertEqual(self.order("restart", coffre, **{"pass": 1, "message": "Affine"}), {})
        self.assertEqual(self.job.assets, [coffre, epee])
        self.assertIn("Affine", (coffre / "rebuild" / "reprise.md").read_text())
        self.assertEqual((card(coffre)["version"], card(epee)["version"]), (2, 1))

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

    @unittest.skip("vise l'ancienne page : à réécrire au lot 2 de la refonte, avec live.js")
    def test_page(self):
        """Dans un vrai Chrome : créer un objet avec une référence, choisir, autoriser Drive, arrêter."""
        reference = self.assets.with_name("ref.png")
        Image.new("RGB", (8, 8), "blue").save(reference)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(10_000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(self.url)
            expect(page.locator("main")).to_contain_text("Aucun objet")
            page.click("header [data-a=new]")
            names = page.locator("dialog [name=subject]")
            names.first.fill("Coffre")
            page.click("[data-a=addObject]")
            names.last.fill("Épée")
            page.locator(".object [type=file]").last.set_input_files(reference)
            page.click("dialog .primary")
            page.click("[data-a=edit]")
            self.assertEqual(page.locator(".object img").count(), 1)
            page.click("[data-a=addObject]")
            names.last.fill("Hache")
            page.locator(".remove").last.click()
            self.assertEqual(page.locator(".object").last.locator("img").count(), 1)
            page.click("dialog .primary")
            page.fill("[name=output]", "relatif")
            page.press("[name=output]", "Tab")
            expect(page.locator("#toast")).to_contain_text("chemin complet")
            expect(page.locator("[name=output]")).to_have_value("")
            page.fill("[name=count]", "5")
            page.click("[data-a=launch]")

            page.click(".notice [data-a=answer]")
            self.assertTrue(page.title().startswith("À toi"))
            self.assertIn("Idée <b>4</b>", page.inner_text("dialog"))  # affiché tel quel
            page.click("dialog [data-a=pick-4]")
            page.click("dialog [data-a=keep]")
            page.wait_for_function("data.assets.some(a => a.slug === 'epee' && a.status === 'waiting')")
            page.click("#assetSelect")
            page.get_by_role("option", name="Épée À toi").click()
            page.click(".notice [data-a=answer]")
            page.click("dialog [data-a=keep]")
            expect(page.locator(".notice")).to_contain_text("Drive")
            page.click(".notice [data-a=answer]")
            self.assertEqual(page.get_attribute("dialog a", "href"), "https://accounts.google.com/accord")
            page.click("dialog [data-a=reply-drive]")
            expect(page.locator(".stage.live .head")).to_contain_text("TRELLIS.2 calcule")

            for screen in ("graphe", "atelier", "pipeline"):
                page.evaluate("name => location.hash = name", screen)
                expect(page.locator("nav [aria-current]")).to_have_text(screen.capitalize())
            # Console ouverte pendant que l'agent change, puis saisie dans un champ que la page redessine.
            page.click("[data-a=logs]")
            page.click("[data-a=log-Avertissements]")
            self.assertEqual(page.locator(".console .entry").count(), 0)
            expect(page.locator(".quotas")).to_contain_text("59 %")
            page.click(".agent button:has-text('Claude')")
            self.wait(lambda: config.AGENT == "claude")
            expect(page.locator(".quotas")).to_contain_text("indisponibles")
            page.click("[data-a=logs]")
            page.fill(".inline [name=count]", "6")
            page.press(".inline [name=count]", "Tab")
            page.wait_for_timeout(300)
            page.fill(".inline [name=cut]", "autre-modele")
            page.keyboard.press("Tab")
            self.wait(lambda: config.CUTOUT_MODEL != self.saved["CUTOUT_MODEL"])
            self.assertEqual((config.CUTOUT_MODEL, config.PROPOSALS), ("autre-modele", 6))

            # La confirmation permet de refaire le héros de l'objet affiché, même en cours de calcul.
            page.click(".head [data-a=rerun-0]")
            expect(page.locator("dialog")).to_contain_text("arrêté pour tous les objets")
            page.click("dialog [data-a=again-0-stop]")
            expect(page.locator(".notice")).to_contain_text("Choisis le héros")
            self.assertTrue((self.assets / "epee/archives/reprise_01/hero.png").is_file())
            self.assertEqual(json.loads((self.assets / "epee/request.json").read_text())["proposals"], 6)
            self.assertTrue((self.assets / "coffre/hero.png").is_file())

            page.click("[data-a=stop]")
            page.click("[data-a=halt]")
            expect(page.locator(".controls")).to_contain_text("Reprendre")
            self.assertEqual(errors, [])
            self.http.shutdown()
            self.http.server_close()
            expect(page.locator("footer")).to_contain_text("ne répond pas")
            browser.close()
        self.assertTrue((self.assets / "epee" / "refs" / "01.png").is_file())
        self.assertFalse((self.assets / "coffre" / "refs").exists())
        self.assertEqual(json.loads((self.assets / "coffre" / "request.json").read_text())["proposals"], 5)


if __name__ == "__main__":
    unittest.main()
