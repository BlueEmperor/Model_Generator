"""Le serveur et la vraie page, avec une fausse pipeline : uv run python -m unittest tests.test_serveur"""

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
import server

# Même protocole que pipeline.py, sans aucun service : une série d'idées, le choix du héros, puis l'accord Drive.
FAKE = '''
import json, sys, time
from multiprocessing.connection import Connection
from pathlib import Path
sys.path.insert(0, {root!r})
import link
from PIL import Image
from steps import pick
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
        self.assets = root / "assets"
        (root / "fausse.py").write_text(FAKE.format(root=str(config.ROOT)))
        self.job = server.Job()
        self.saved = dict(vars(config))  # `settings.write` modifie config
        self.addCleanup(lambda: vars(config).update(self.saved))
        vars(config).update(AGENT="codex", AGENT_MODEL="gpt-6.3-astra", AGENT_EFFORT="high")  # pas les réglages de l'utilisateur
        for target in (
            patch.object(config, "ASSETS_DIR", self.assets),
            patch.object(config, "SETTINGS_FILE", root / "reglages.json"),
            patch.object(server, "PIPELINE", [sys.executable, str(root / "fausse.py")]),
            patch.object(server, "job", self.job),
            patch("steps.trellis.archive_remote"),
            patch("services.limits.read", self.limits),
        ):
            target.start()
            self.addCleanup(target.stop)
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

    def post(self, name, headers={}, **content):
        request = urllib.request.Request(self.url + "send/" + name, json.dumps(content).encode(), {"Content-Type": "application/json"} | headers)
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

    def wait(self, condition):
        deadline = time.monotonic() + 15
        while not condition():
            self.assertLess(time.monotonic(), deadline, list(self.job.events))
            time.sleep(0.05)

    def launch(self, *subjects):
        return self.post("launch", objects=[{"subject": s, "references": []} for s in subjects])

    def test_parcours(self):
        self.assertIsNone(self.data()["asset"])
        self.assertEqual(self.launch("Coffre", "Épée"), {"asset": "coffre"})
        self.wait(lambda: self.data("coffre")["question"])
        self.assertIn("en cours", self.launch("autre")["error"])
        self.assertFalse((self.assets / "autre").exists())
        data = self.data("coffre")
        self.assertEqual([hero["number"] for hero in data["heroes"]], [1, 2, 4])
        self.assertEqual([a["status"] for a in sorted(data["assets"], key=lambda a: a["slug"])], ["waiting", "running"])
        self.assertIn("plus de réponse", self.post("drive", asset="coffre")["error"])  # pas la question posée
        self.assertEqual(self.post("hero", asset="coffre", number=4), {})
        self.wait(lambda: self.data("epee")["question"])
        self.assertIsNone(self.data("coffre")["question"])
        self.assertIn("en cours", self.post("hero", asset="coffre", number=1)["error"])  # déjà choisi : il faut d'abord arrêter
        self.assertEqual(self.post("hero", asset="epee", number=1), {})
        self.wait(lambda: (self.data("coffre")["question"] or {}).get("name") == "drive")
        self.assertEqual(self.data("coffre")["steps"][1]["finished"], 2)

        self.post("drive", asset="epee")  # l'accord vaut pour tous les objets
        self.wait(lambda: self.data("coffre")["steps"][1]["finished"] == 3)
        self.assertEqual(self.post("stop", asset="coffre"), {})
        self.assertTrue((self.assets / "coffre" / "gpu_rendu").exists())  # elle a eu le temps de finir proprement
        self.assertEqual(self.data("coffre")["steps"][1]["status"], "stopped")

        self.assertEqual(self.post("hero", asset="coffre", number=2), {})  # nouveau héros : l'ancien est archivé
        self.assertTrue((self.assets / "coffre" / "archives" / "reprise_01" / "hero.png").exists())
        self.wait(lambda: self.data("coffre")["question"])
        self.assertEqual(self.data("coffre")["run"]["hero"], 2)

    def test_erreur(self):
        (self.assets / "coffre").mkdir(parents=True)
        (self.assets / "coffre" / "panne").touch()
        self.launch("coffre")
        self.wait(lambda: self.job.question)
        self.post("hero", asset="coffre", number=1)
        self.wait(lambda: self.job.question and self.job.question["name"] == "drive")
        self.post("drive", asset="coffre")
        self.wait(lambda: not self.job.running)
        step = self.data("coffre")["steps"][1]
        self.assertEqual((step["status"], step["message"]), ("error", "Panne simulée"))
        self.post("resume", asset="coffre")
        self.wait(lambda: self.job.question)
        self.assertEqual(self.data("coffre")["steps"][1]["status"], "waiting")

    def test_reglages(self):
        self.assertEqual(self.post("settings", count=6, gpu="A100", agent="Gemini", agentModel="gemini-4-carbon", texture="2048", output="~/Modèles", style="Rapide"), {})
        saved = json.loads(config.SETTINGS_FILE.read_text())
        self.assertEqual((saved["PROPOSALS"], saved["COLAB_GPUS"], saved["AGENT"], saved["AGENT_MODEL"], saved["TRELLIS"]["texture_size"]), (6, ["A100"], "agy", "gemini-4-carbon", 2048))
        self.assertEqual(saved["TRELLIS"]["decimation_target"], self.saved["TRELLIS"]["decimation_target"])
        self.assertEqual(saved["OUTPUT_DIR"], str(Path.home() / "Modèles"))
        before = config.SETTINGS_FILE.read_text()
        for wrong in ({"count": 9}, {"count": "x"}, {"iou": 2}, {"agent": "?"}, {"agent": "Claude"}, {"agentModel": "gpt-6.3-astra"}, {"effort": "xhigh"}, {"gpu": "T4"}, {"output": "relatif"}, {"blender": "absent"}, {"count": 3, "port": 0}):
            self.assertIn("refusé", self.post("settings", **wrong)["error"], wrong)
        self.assertEqual(config.SETTINGS_FILE.read_text(), before)
        self.assertEqual(self.data()["settings"]["count"], 6)

    def test_echec_d_un_seul_objet(self):
        """Il est signalé tout de suite, sans attendre la fin des autres, et un ancien message ne revient pas ensuite."""
        self.launch("coffre", "épée")
        self.wait(lambda: self.job.question)
        self.job.failed.add("coffre")
        self.job.record("Colab", "Pas de raw.glb", "coffre", "error")
        self.assertEqual({a["slug"]: a["status"] for a in self.data()["assets"]}, {"coffre": "error", "epee": "running"})
        self.assertEqual(self.data("coffre")["steps"][0]["message"], "Pas de raw.glb")
        self.post("stop", asset="coffre")
        self.post("resume", asset="coffre")
        self.assertNotIn("raw.glb", json.dumps(self.data("coffre")["steps"]))

    def test_terminal_ferme(self):
        """Fermer le terminal, ou tuer le serveur, arrête la pipeline : elle ne continue pas seule à occuper le GPU."""
        for how in (signal.SIGHUP, signal.SIGKILL):
            with self.subTest(how):
                root = Path(tempfile.mkdtemp(dir=self.assets.parent))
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
        (self.assets / "coffre").mkdir(parents=True)
        self.assertEqual(self.post("settings", {"Host": "pirate.example"}, count=1), {"code": 403})
        self.assertEqual(self.post("settings", {"Content-Type": "text/plain"}, count=1), {"code": 400})
        self.assertFalse(config.SETTINGS_FILE.exists())
        self.assertIn("n'existe pas", self.post("stop", asset="../..")["error"])
        self.assertIn("error", self.post("inconnu", asset="coffre"))
        for path in ("files/coffre/..%2Frequest.json", "files/../x", "model/coffre", "../config.py", "%2e%2e/config.py", "files/absent/p1"):
            with self.assertRaises(urllib.error.HTTPError) as refused:
                self.get(path)
            self.assertEqual(refused.exception.code, 404, path)
            refused.exception.close()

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
