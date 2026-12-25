"""Le serveur et la vraie page, avec une fausse pipeline : uv run tests/lancer.py serveur"""

import base64
import ctypes
import io
import json
import os
import pty
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from functools import cache
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from PIL import Image
from playwright.sync_api import expect

import check
import config
import jobs
import projects
import server
import settings
from navigateur import chrome
from services import flux, trellis_local
from state import card, load_json, origin, series
from steps import pick_views, trellis

PIXEL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
# La vraie pipeline, avec de fausses étapes : quatre images par série (Flow oublie la 3), puis chaque question à son tour.
# Le brut calcule 60 s, sauf si le dossier de l'objet contient « vite », « panne », « google_muet » ou « sans_brut ».
# Avec « google_muet », le GPU n'est pas rendu à la fin. Avec « lent », le détourage et la reconstruction durent 60 s. Avec « deconnecte », Flow attend 60 s une connexion à Google.
# Un seul processus par lot de tests charge tout cela, puis se dédouble pour chaque objet : le charger 170 fois coûtait près de deux minutes de calcul.
FAKE = '''
import json, os, signal, socket, subprocess, sys, time
from multiprocessing.connection import Connection
from pathlib import Path
sys.path.insert(0, {root!r})
import config, link, pipeline
from PIL import Image, ImageDraw
from state import load_json, pending
from services import flow
from steps import clay, cutout, grid, heroes, ideas, rebuild, trellis, views
def refused(*_, **__): raise AssertionError("un test ne lance aucun programme")
real_popen, subprocess.Popen = subprocess.Popen, refused  # jamais les vrais agy, Flow, Colab ou rclone
for step in sum(pipeline.STEPS, []):
    if step.__name__ not in ("steps.pick", "steps.clay", "steps.views", "steps.pick_views"):  # celles-ci, avec un faux Blender et un faux Flow
        step.run = refused
flow.open_page = refused  # un Chrome déjà ouvert répondrait sans passer par Popen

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
        if (a / "deconnecte").exists():
            link.waiting("login")
            time.sleep(60)
        asked = pending(a)
        for n in (1, 2, 4):
            if n <= asked["proposals"]:
                picture(a / "proposals" / f"{{asked['first'] + n - 1:02d}}.png", "red")
        heroes.close(a)

def cutout_run(assets):
    for a in assets:
        if (a / "lent").exists():
            time.sleep(60)
        (a / "hero_cut.png").write_bytes((a / "hero.png").read_bytes())

def trellis_run(assets):
    config.GPU_FILE.write_text("loué")
    try:
        trellis_work(assets)
    finally:
        if not (assets[0] / "google_muet").exists():
            config.GPU_FILE.unlink()

def trellis_work(assets):
    (assets[0] / "drive.json").write_text("{{}}")
    link.task(2)
    link.ask_now("drive", 60, url="https://accounts.google.com/accord")
    link.task(3)
    if (assets[0] / "panne").exists():
        raise RuntimeError("Panne simulée")
    if (assets[0] / "google_muet").exists():
        raise RuntimeError("Google n'a pas répondu")
    if (assets[0] / "sans_brut").exists():
        return link.event("Colab", "Pas de raw.glb", assets[0], "error")
    link.event("Colab", "TRELLIS.2 calcule")
    if not (assets[0] / "vite").exists():
        time.sleep(60)
    for a in assets:
        (a / "trellis" / "trellis2_1024").mkdir(parents=True)
        (a / "trellis" / "trellis2_1024" / "raw.glb").touch()

def render(a, turn):
    for view in views.CAMERAS:
        picture(a / "views" / f"clay_{{view}}.png", "gray")
    (a / "views" / "cameras.tmp").write_text(json.dumps({{"turn": turn}}))

def paint(todo):
    for a, wanted in todo.items():
        (a / "views" / "attempts").mkdir(exist_ok=True)
        for view in wanted:
            picture(views._next_attempt(a, view), "red")

def grid_run(assets):
    for a in assets:
        for view in views.CAMERAS:
            for name in (view, f"clay_{{view}}"):
                picture(a / "views" / "grid" / f"{{name}}.png", "red")

def rebuild_run(assets):
    for a in assets:
        if (a / "lent").exists():
            time.sleep(60)
        folder = a / "rebuild" / "passes" / "001"
        picture(folder / "render_hero.png", "red")
        (folder / "build.py").touch()
        (folder / "model.glb").write_bytes(b"passe")
        (folder / "measures.json").write_text(json.dumps({{"silhouettes": {{"hero": 0.9}}, "triangles": 12, "pieces_non_etanches": {{}}}}))
        (a / "rebuild" / "model.glb").write_bytes(b"glTF")

ideas.run, heroes.run, cutout.run, trellis.run = ideas_run, heroes_run, cutout_run, trellis_run
clay._render, views.paint = render, paint
grid.run, rebuild.run = grid_run, rebuild_run

def born():
    """Attend une demande, et rend ce qu'elle contient dans un nouveau processus, seul de sa session et adopté par celui des tests."""
    asked = socket.socket(fileno=int(sys.argv[1]))
    while True:
        content, fds, *_ = socket.recv_fds(asked, 10_000, 3)
        if not content:
            sys.exit()  # les tests sont finis
        reader, writer = os.pipe()
        if between := os.fork():
            os.close(writer)
            os.waitpid(between, 0)
            asked.send(os.read(reader, 20))
            for fd in (reader, *fds):
                os.close(fd)
            continue
        if os.fork():
            os._exit(0)
        os.setsid()
        signal.signal(signal.SIGINT, signal.default_int_handler)
        for fd, output in zip(fds[1:], (1, 2)):
            os.dup2(fd, output)
            os.close(fd)
        os.write(writer, str(os.getpid()).encode())
        for fd in (reader, writer, asked.detach()):
            os.close(fd)
        return Connection(fds[0]), *map(Path, json.loads(content))

link.channel, config.GPU_FILE, asset = born()
try:
    sleep = real_popen(["sleep", "60"])  # un programme de l'étape : il ne doit jamais lui survivre
    pipeline.run(asset)
except link.Waiting:
    pass
except KeyboardInterrupt:
    (asset / "gpu_rendu").touch()
    sys.exit(130)
except Exception as error:
    link.event("Pipeline", str(error), level="error")
    sys.exit(1)
'''


SLOW = '''
import signal, sys, threading, time
signal.signal(signal.SIGINT, signal.default_int_handler)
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
import config, jobs, projects, server
server.webbrowser.open = lambda *_: None
config.PORT, config.PROJECTS_FILE = 0, Path({known!r})
config.GPU_FILE = Path({known!r}).with_name("gpu_loue")
config.GPU_FILE.touch()  # laissé par une coupure
jobs.colab.release = lambda: config.GPU_FILE.rename(config.GPU_FILE.with_name("verifie"))
jobs.PIPELINE = [sys.executable, {slow!r}]
projects.open_folder(Path({asset!r}).parent.parent)
server.queue = jobs.Queue()
with server.queue.lock:
    server.queue.add(Path({asset!r}))
server.serve()
'''

# Les deux programmes du flux : celui qui écrit répète la demande, celui qui dessine rend un carré, en 60 s si le prompt contient « lent ».
FLUX = """#!{python}
# /sdapi/v1/img2img init_images extra_images
import base64, io, json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from PIL import Image
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "messages" in asked:
            answer = {{"choices": [{{"message": {{"content": asked["messages"][-1]["content"]}}}}]}}
        else:
            time.sleep(60 if "lent" in asked["prompt"] else 0)
            image = io.BytesIO()
            Image.new("RGB", (8, 8), "blue" if "init_images" in asked else "red").save(image, "PNG")
            answer = {{"images": [base64.b64encode(image.getvalue()).decode()]}}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())
    def log_message(self, *_): pass
HTTPServer(("127.0.0.1", int(sys.argv[-1])), Handler).serve_forever()
"""

expect.set_options(timeout=15_000)  # les autres tests tournent en même temps


real_killpg = os.killpg


def killpg(pid, name):
    """Un faux processus (MagicMock) a le numéro 1, et killpg(1) atteint tous les programmes de l'utilisateur : sa session se ferme."""
    if type(pid) is not int or pid <= 1:
        raise AssertionError(f"un test allait arrêter toute la session ({pid!r})")
    real_killpg(pid, name)


@cache
def mother() -> socket.socket:
    """Le processus qui a tout chargé. Il finit avec celui des tests, quand cette connexion se ferme."""
    ctypes.CDLL(None).prctl(36, 1)  # PR_SET_CHILD_SUBREAPER : ses petits-enfants deviennent nos enfants, que jobs.py peut attendre
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    subprocess.Popen([sys.executable, "-c", FAKE.format(root=str(config.CODE)), str(theirs.fileno())], cwd=config.CODE, stdin=subprocess.DEVNULL, pass_fds=[theirs.fileno()], start_new_session=True)
    theirs.close()
    return ours


class Born:
    """Ce que jobs.py utilise de Popen, pour un processus né de `mother`."""

    def __init__(self, command, pass_fds, **_):
        gpu_file, _, asset = command
        socket.send_fds(mother(), [json.dumps([gpu_file, asset]).encode()], [*pass_fds, 1, 2])
        self.pid, self.code, self.lock = int(mother().recv(20)), None, threading.Lock()

    def wait(self, options=0):
        with self.lock:
            if self.code is None and (ended := os.waitpid(self.pid, options))[0]:
                self.code = os.waitstatus_to_exitcode(ended[1])
            return self.code

    def poll(self):
        return self.wait(os.WNOHANG)

    def kill(self):
        os.kill(self.pid, signal.SIGKILL)


class Serveur(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.saved = dict(vars(config))  # `settings.write` modifie config
        self.addCleanup(lambda: vars(config).update(self.saved))
        vars(config).update(AGENT="codex", AGENT_MODEL="gpt-6.3-astra", AGENT_EFFORT="high", TRELLIS_ON="colab", RAW_MODEL="TRELLIS.2")  # pas les réglages de l'utilisateur
        for target in (
            patch.object(config, "PROJECTS_DIR", root / "projets"),
            patch.object(config, "PROJECTS_FILE", root / "projets.json"),
            patch.object(config, "SETTINGS_FILE", root / "reglages.json"),
            patch.object(config, "GPU_FILE", root / "gpu_loue"),
            patch.object(jobs.colab, "release", self.release),
            patch.object(jobs, "PIPELINE", [str(root / "gpu_loue")]),
            patch.object(jobs, "subprocess", SimpleNamespace(Popen=Born, DEVNULL=subprocess.DEVNULL)),
            patch.object(server, "queue"),
            patch.object(jobs.os, "killpg", killpg),
            patch("services.limits.read", self.limits),
        ):
            target.start()
            self.addCleanup(target.stop)
        self.folder = root
        self.restart()
        self.project = projects.create("Forge")
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.addCleanup(lambda: server.queue.close())

    def restart(self):
        """Comme quitter et relancer le serveur : seul ce qui est sur le disque reste."""
        if isinstance(server.queue, jobs.Queue):
            server.queue.close()
        server.queue = jobs.Queue()

    def idle(self):
        return not any(job.running for job in server.queue.jobs.values())

    google = True  # il confirme que le GPU est rendu
    answers = threading.Event()  # il répond ; effacé, il se fait attendre
    answers.set()

    def release(self):  # jamais le vrai CLI Colab dans les tests
        self.answers.wait(10)
        if self.google:
            config.GPU_FILE.unlink(missing_ok=True)
        return self.google

    used = 59

    def limits(self, agent):  # jamais les vrais CLI dans les tests
        if agent == "claude":
            raise RuntimeError("déconnecté")
        return [{"name": "Semaine", "used": self.used, "reset": None}]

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
            queue = server.queue
            jobs_now = {name: (job.tool, job.step, job.running, job.settled, job.stopped, job.process.poll()) for name, job in list(queue.jobs.items())}
            self.assertLess(time.monotonic(), deadline, (queue.names, queue.allowed, queue.held, jobs_now, list(queue.events)))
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

    def state(self, asset):
        """L'état de son étape en cours, et ce que la page en dit."""
        step = next((s for s in self.shown(asset)["steps"] if s["status"] != "done"), {"status": "done"})
        return step["status"], step.get("question") or step.get("reason") or step.get("message")

    def ready(self, *names):
        """Des objets au héros déjà détouré : leur prochaine étape est le brut, qui calcule 60 s après l'accord Drive."""
        created = self.create(*names)
        for asset in created:
            Image.new("RGBA", (8, 8), "red").save(asset / "hero_cut.png")
        return created

    def uncut(self, *names):
        """Des objets au héros déposé, à détourer, ce qui dure 60 s."""
        created = self.create(*names)
        for asset in created:
            Image.new("RGB", (8, 8), "red").save(asset / "hero.png")
            (asset / "lent").touch()
        return created

    def compute(self, asset):
        self.order("start", asset, step=1)
        self.wait(lambda: self.question(asset) == "drive")
        self.assertEqual(self.order("drive", asset), {})
        self.wait(lambda: self.question(asset) != "drive")

    def test_file(self):
        """A attend son héros pendant que B calcule. La file se réordonne, et une réponse tardive ne touche rien."""
        [coffre] = self.create("Coffre")
        epee, hache, canon = self.ready("Épée", "Hache", "Canon")
        self.assertFalse(server.queue.jobs)  # créer et décrire ne lancent rien
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        self.compute(epee)
        self.assertEqual((self.state(coffre), self.state(epee)[0]), (("waiting", "hero"), "running"))
        self.assertEqual([hero["number"] for hero in self.shown(coffre)["heroes"]], [1, 2, 4])
        self.assertIn("en cours de calcul", self.post("open", path=str(self.folder), copy="clone")["error"])

        self.post("enqueue", project=self.project, assets=[hache.name, canon.name, coffre.name])  # le dernier n'est pas prêt : ignoré
        self.assertEqual(self.data()["queue"], [hache.name, canon.name])
        self.assertEqual(self.state(hache), ("queued", "Colab occupé par « Épée »"))
        self.assertEqual(self.order("move", canon, before=hache.name), {})
        self.assertIn("a changé", self.order("move", canon, before=epee.name)["error"])  # celui-là calcule déjà
        self.assertEqual(self.data()["queue"], [canon.name, hache.name])

        old = card(coffre)["run"]
        for name, asset, content in (("drive", coffre, {}), ("front", coffre, {"view": "front"}), ("front", epee, {"view": "front"}), ("drive", hache, {})):
            self.assertIn("plus de réponse", self.order(name, asset, **content)["error"])
        self.assertIn("n'existe pas", self.order("hero", coffre, number=3)["error"])  # Flow l'a oubliée
        self.assertEqual(self.order("hero", coffre, number=4), {})
        self.wait(lambda: self.state(coffre) == ("queued", "Colab occupé par « Épée »"))  # détouré pendant ce temps
        self.assertTrue((coffre / "hero_cut.png").exists())
        self.assertEqual(self.data()["queue"], [coffre.name, canon.name, hache.name])  # les objets commencés passent devant
        late = {"project": self.project, "asset": coffre.name, "run": old}
        self.assertIn("a changé", self.post("hero", **late, number=1)["error"])
        self.assertIn("a changé", self.post("hero", **late | {"run": card(coffre)["run"], "project": "autre"}, number=1)["error"])
        self.assertEqual((self.shown(coffre)["run"]["hero"], card(coffre)["version"]), (4, 1))

        self.assertIn("pas en cours", self.order("stop", hache)["error"])  # un onglet en retard n'arrête pas les autres
        self.assertEqual(self.order("dequeue", canon), {})
        self.assertEqual(self.state(canon)[0], "ready")
        self.assertIn("plus en file", self.order("dequeue", canon)["error"])
        self.assertEqual(self.order("stop", epee), {})
        self.assertTrue((epee / "gpu_rendu").exists())  # elle a eu le temps de finir proprement
        self.assertEqual(self.state(epee)[0], "stopped")
        self.wait(lambda: self.question(coffre) == "drive")  # la suite part seule
        self.assertEqual(self.data()["queue"], [hache.name])
        self.assertEqual((self.shown(coffre)["steps"][1]["finished"], self.shown(coffre)["steps"][1]["url"]), (2, "https://accounts.google.com/accord"))

        self.assertEqual(self.order("hero", coffre, number=2), {})  # nouveau héros : l'ancien est archivé, et l'objet rend Colab
        self.assertTrue((coffre / "archives" / "reprise_01" / "hero.png").exists())
        self.assertEqual(card(coffre)["version"], 2)
        self.wait(lambda: self.state(coffre) == ("queued", "Colab occupé par « Hache »"))
        self.assertEqual((self.shown(coffre)["run"]["hero"], self.data()["queue"]), (2, [coffre.name]))

    def test_outils(self):
        """Colab, Flow et le détourage servent des objets différents en même temps, chacun un seul. Arrêter l'un ne touche pas les autres."""
        one = patch.dict(config.PARALLEL, Flow=1)
        one.start()
        self.addCleanup(one.stop)
        [epee] = self.ready("Épée")
        coffre, hache = self.uncut("Coffre", "Hache")
        lampe, canon = self.create("Lampe", "Canon")
        (lampe / "deconnecte").touch()
        self.compute(epee)
        for asset in (coffre, hache, lampe):
            self.order("start", asset, step=0)
        self.wait(lambda: self.question(lampe) == "login")
        self.order("start", canon, step=0)
        self.wait(lambda: self.state(canon) == ("queued", "Flow occupé par « Lampe »"))  # ses idées sont faites
        self.assertTrue((canon / "ideas.json").exists())
        self.assertEqual([self.state(a)[0] for a in (epee, coffre)], ["running", "running"])
        self.assertEqual((self.state(hache), self.data()["queue"]), (("queued", "GPU local occupé par « Coffre »"), [canon.name, hache.name]))
        self.assertFalse(self.data()["paused"])

        self.assertEqual(self.order("stop", coffre), {})
        self.wait(lambda: self.state(hache)[0] == "running")
        self.assertEqual([self.state(a)[0] for a in (epee, coffre, lampe)], ["running", "ready", "waiting"])
        self.assertEqual([(a / "gpu_rendu").exists() for a in (epee, coffre, lampe)], [False, True, False])
        self.order("stop", epee)
        self.assertEqual([self.state(a)[0] for a in (epee, hache, lampe)], ["stopped", "running", "waiting"])

        # Trois calculs coupés par un redémarrage : tous arrêtés proprement, et en tête de file.
        self.order("resume", epee)
        self.wait(lambda: self.question(epee) == "drive")
        self.restart()
        self.assertTrue(all((a / "gpu_rendu").exists() for a in (epee, hache, lampe)))
        self.assertEqual((set(self.data()["queue"][:3]), self.data()["queue"][3:]), ({epee.name, hache.name, lampe.name}, [canon.name]))
        time.sleep(0.5)
        self.assertEqual((server.queue.jobs, self.data()["paused"]), ({}, True))
        self.post("continue")
        self.wait(lambda: (self.question(epee), self.question(lampe), self.state(hache)[0]) == ("drive", "login", "running"))

    def test_arret_au_changement_d_outil(self):
        """Arrêté à l'instant où il change d'outil, un objet ne repart pas."""
        [coffre] = self.ready("Coffre")
        for relayed_first in (True, False):
            with self.subTest(relayed_first):
                server.queue.allowed.clear()
                with patch.object(jobs.subprocess, "Popen"), patch.object(jobs.Job, "_listen"), patch.object(jobs.os, "killpg"):
                    job = server.queue.jobs[coffre.name] = jobs.Job(coffre, "Colab", server.queue)
                    server.queue._write([coffre.name])
                    for step in (lambda: job._hear("relay"), job.interrupt)[:: 1 if relayed_first else -1]:
                        step()
                self.assertEqual((job.settled, job.stopped, coffre.name in server.queue.allowed), (relayed_first, not relayed_first, relayed_first))
                if relayed_first:  # la page le montrait encore en cours : Arrêter le retire de la file
                    job.running = False
                    job.finished.set()
                    self.assertEqual(self.order("stop", coffre), {})
                    self.assertEqual(self.data()["queue"], [])
                job.running = False
                job.finished.set()

    def test_tour_garde(self):
        """Un outil se libère pendant que le premier de la file ferme son processus précédent : le suivant ne prend pas son tour."""
        coffre, hache = self.ready("Coffre", "Hache")
        with patch.object(jobs.subprocess, "Popen"), patch.object(jobs.Job, "_listen"):
            closing = server.queue.jobs[coffre.name] = jobs.Job(coffre, "GPU local", server.queue)
            server.queue._write([coffre.name, hache.name])
            closing._hear("relay")
            server.queue.allowed.add(hache.name)
            server.queue.advance()
            self.assertNotIn(hache.name, server.queue.jobs)
            server.queue.end(closing)
            self.assertEqual((server.queue.jobs[coffre.name].tool, hache.name in server.queue.jobs), ("Colab", False))
            job = server.queue.jobs[coffre.name]
            job.running = False
            job.finished.set()

    def test_arret_au_demarrage(self):
        """Un arrêt pendant les imports de la vraie pipeline n'est jamais perdu."""
        (self.folder / "config.py").write_text("import time\nprint('import', flush=True)\ntry: time.sleep(30)\nexcept KeyboardInterrupt: time.sleep(30)\n")  # avalé, comme par numba
        script = f"import runpy, sys; sys.path[:0] = [{str(self.folder)!r}, {str(config.CODE)!r}]; runpy.run_module('pipeline', run_name='__main__')"
        process = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(process.stdout.close)
        process.stdout.readline()
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(5), -signal.SIGINT)

    def test_redemarrage(self):
        """Ni la file, ni les attentes, ni les échecs ne se perdent, et rien ne repart sans l'utilisateur."""
        coffre, hache = self.create("Coffre", "Hache")
        epee, canon, broken = self.ready("Épée", "Canon", "Fêlé")
        (broken / "panne").touch()
        self.order("start", broken, step=1)
        self.wait(lambda: self.question(broken) == "drive")
        self.order("drive", broken)
        self.wait(lambda: self.state(broken) == ("error", "Panne simulée"))
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        self.compute(epee)
        self.order("start", canon, step=1)
        self.restart()
        self.assertTrue((epee / "gpu_rendu").exists())
        self.assertEqual((self.data()["queue"], self.data()["paused"]), ([epee.name, canon.name], True))  # le calcul coupé garde sa place
        self.assertEqual([self.state(a) for a in (coffre, epee, broken)], [("waiting", "hero"), ("queued", "File en pause"), ("error", "Panne simulée")])
        time.sleep(0.5)
        self.assertFalse(server.queue.jobs)

        # Un départ demandé n'entraîne pas les autres. L'image oubliée par Flow n'est pas redemandée après la réponse.
        self.order("auto", coffre, step=1, enabled=False)
        self.assertEqual(self.order("hero", coffre, number=1), {})
        self.wait(lambda: self.state(coffre)[0] == "ready")
        self.wait(self.idle)
        self.assertFalse((coffre / "proposals" / "03.png").exists())
        self.assertEqual((self.data()["queue"], self.data()["paused"]), ([epee.name, canon.name], True))

        # L'échec reste, même mis en file puis retiré, jusqu'à ce que l'objet reparte vraiment.
        self.assertEqual(self.post("continue"), {})
        self.wait(lambda: self.question(epee) == "drive")
        self.assertFalse(self.data()["paused"])
        self.order("resume", broken)
        self.assertEqual(self.state(broken)[0], "queued")
        self.order("dequeue", broken)
        self.assertEqual(self.state(broken), ("error", "Panne simulée"))
        (broken / "panne").unlink()
        self.order("dequeue", canon)
        self.order("resume", broken)
        self.order("stop", epee)
        self.wait(lambda: self.question(broken) == "drive")
        self.assertIsNone(card(broken)["failed"])

    def test_echecs(self):
        """Un échec, même au départ, laisse passer les suivants. Un GPU peut-être resté loué met Colab en pause, et lui seul."""
        nameless, coffre = self.create("Vide", "Coffre")
        blocked, broken, epee = self.ready("Bloqué", "Fêlé", "Épée")
        for asset, name in ((broken, "sans_brut"), (blocked, "google_muet")):
            (asset / name).touch()
        self.google = False
        self.order("start", blocked, step=1)
        self.wait(lambda: self.question(blocked) == "drive")
        with patch.dict(config.PARALLEL, Gemini=0):
            self.order("start", nameless, step=0)
            self.order("edit", nameless, changes={"description": ""})  # vidée pendant l'attente
        for asset in (broken, epee):
            self.order("start", asset, step=1)
        self.assertEqual(self.state(nameless), ("error", "Décris l'objet avant de démarrer."))
        self.order("drive", blocked)
        self.wait(lambda: self.state(blocked)[0] == "error")
        self.wait(self.idle)
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        self.order("hero", coffre, number=1)
        paused = ("queued", "Colab en pause, à vérifier")
        self.wait(lambda: self.state(coffre) == paused)  # détouré, puis retenu lui aussi
        self.assertEqual((self.state(broken), self.data()["paused"]), (paused, True))
        self.order("dequeue", coffre)
        self.order("resume", blocked)  # relancé par l'utilisateur : il a vérifié
        self.wait(lambda: self.question(broken) == "drive")
        self.assertFalse(self.data()["paused"])
        self.order("drive", broken)
        self.wait(lambda: self.question(epee) == "drive")
        self.assertEqual(self.state(broken), ("error", "Pas de raw.glb"))  # rien n'est tenté après
        self.assertNotIn("raw.glb", json.dumps(self.shown(epee)["events"]))
        self.google = True
        server.queue.jobs[epee.name].process.kill()
        self.wait(lambda: self.state(epee)[0] == "error")
        self.assertIn("brutalement", self.state(epee)[1])
        self.wait(lambda: self.question(blocked) == "drive")
        self.google = False
        self.order("start", coffre, step=1)
        self.order("drive", blocked)
        self.wait(lambda: self.state(coffre) == paused)
        self.post("continue")
        self.wait(lambda: self.question(coffre) == "drive")
        with patch("pipeline.tool", return_value=None):  # terminé juste avant une coupure brutale : il quitte la file
            self.order("start", epee, step=1)
            self.order("resume", epee)
        self.assertEqual(self.data()["queue"], [])

    def alive(self, group):
        """Les programmes encore ouverts de ce calcul."""
        listed = subprocess.run(["ps", "-eo", "pgid=,stat=,args="], capture_output=True, text=True).stdout.splitlines()
        return [line for line in listed if line.split()[0] == str(group) and not line.split()[1].startswith("Z")]

    def test_gpu_incertain(self):
        """« Arrêtée » n'apparaît qu'une fois le GPU rendu. Sinon l'objet le dit, et personne n'en demande un autre, même après un redémarrage."""
        self.answers = threading.Event()
        epee, hache = self.ready("Épée", "Hache")
        (epee / "google_muet").touch()
        self.compute(epee)
        self.order("start", hache, step=1)
        stopping = threading.Thread(target=self.order, args=("stop", epee))
        stopping.start()
        self.wait(lambda: server.queue.jobs[epee.name].process.poll() is not None)  # la pipeline est finie, pas le nettoyage
        self.assertEqual((self.state(epee)[0], self.state(hache)[0]), ("stopping", "queued"))
        self.google = False
        self.answers.set()
        stopping.join()
        paused = ("queued", "Colab en pause, à vérifier")
        self.assertEqual((self.state(epee), self.state(hache)), (("error", jobs.GPU_UNSURE), paused))
        self.assertEqual(self.data()["held"], jobs.GPU_UNSURE)

        self.restart()  # le doute survit, et la vérification recommence avant tout départ
        self.answers.clear()
        server.queue.check_gpu()
        self.post("continue")
        self.assertEqual(self.state(hache), ("queued", "Vérification du GPU précédent"))
        self.answers.set()
        self.wait(lambda: self.state(hache) == paused)
        self.assertTrue(config.GPU_FILE.exists())
        self.google = True
        self.restart()
        server.queue.check_gpu()
        self.post("continue")
        self.wait(lambda: self.question(hache) == "drive")
        self.assertIsNone(self.data()["held"])

        self.answers.clear()  # tuée pendant un arrêt : le serveur rend le GPU à sa place
        job = server.queue.jobs[hache.name]
        self.assertEqual(len(self.alive(job.process.pid)), 2)
        job.process.kill()
        self.wait(lambda: not self.alive(job.process.pid))
        self.assertEqual(self.state(hache)[0], "waiting")
        self.answers.set()
        self.wait(lambda: self.state(hache)[0] == "error")
        self.assertFalse(config.GPU_FILE.exists())
        self.assertIsNone(self.data()["held"])

    def test_arrets(self):
        """Arrêter, puis fermer le serveur, à chaque sorte de travail : aucun programme ne reste, et les résultats complets sont gardés."""
        [lampe] = self.create("Lampe")
        [coffre] = self.uncut("Coffre")
        [epee] = self.ready("Épée")
        canon = self.finished("Canon")
        (canon / "lent").touch()
        (lampe / "deconnecte").touch()  # une opération Flow
        everyone, steps = (lampe, coffre, epee, canon), (0, 0, 1, 3)
        for asset, step in zip(everyone, steps):
            self.assertEqual(self.order("rerun" if asset == canon else "start", asset, step=step), {})
        busy = lambda: self.question(lampe) == "login" and self.question(epee) == "drive" and all(self.state(a)[0] == "running" for a in (coffre, canon))
        self.wait(busy)
        groups = [server.queue.jobs[a.name].process.pid for a in everyone]
        for asset in everyone:
            self.assertEqual(self.order("stop", asset), {})
        self.assertEqual([self.alive(group) for group in groups], [[]] * 4)
        self.assertNotIn("error", [self.state(asset)[0] for asset in everyone])
        self.assertTrue((canon / "trellis/trellis2_1024/raw.glb").exists() and (epee / "hero_cut.png").exists())
        for asset, step in zip(everyone, steps):
            self.assertEqual(self.order("start" if self.state(asset)[0] == "ready" else "resume", asset, step=step), {})
        self.wait(busy)
        groups = [server.queue.jobs[a.name].process.pid for a in everyone]
        server.queue.close()
        self.assertEqual([self.alive(group) for group in groups], [[]] * 4)
        self.assertFalse(config.GPU_FILE.exists())
        self.assertEqual({a.name for a in everyone}, set(jobs.Queue().names))

    def test_vues(self):
        """L'avant et les vues attendent sur le disque ; une repeinte demandée est faite une seule fois."""
        [asset] = self.ready("Coffre")
        (asset / "trellis" / "trellis2_1024").mkdir(parents=True)
        (asset / "trellis" / "trellis2_1024" / "raw.glb").touch()
        tries = lambda: [len(view["attempts"]) for view in self.shown(asset)["views"]]
        self.order("start", asset, step=2)
        self.wait(lambda: self.question(asset) == "front")
        (asset / "views" / "clay_top.png").unlink()  # refaite si l'argile l'était
        self.restart()
        self.assertIn("ne peut pas", self.order("front", asset, view="top")["error"])
        self.order("front", asset, view="front")
        self.wait(lambda: self.question(asset) == "views")
        self.assertFalse((asset / "views" / "clay_top.png").exists())
        self.assertEqual((load_json(asset / "views/cameras.json")["turn"], tries()), (0, [1] * 6))
        kept = dict.fromkeys(("front", "back", "left", "right", "top", "bottom"), 0)
        self.assertIn("n'existe pas", self.order("views", asset, keep=kept | {"back": 9}, redo=[])["error"])
        self.order("views", asset, keep=kept, redo=["back"])
        self.wait(lambda: self.question(asset) == "views")
        self.restart()
        self.assertEqual((tries(), [view["kept"] for view in self.shown(asset)["views"]]), ([1, 2, 1, 1, 1, 1], [0, 1, 0, 0, 0, 0]))
        self.order("auto", asset, step=3, enabled=False)
        self.order("views", asset, keep=kept, redo=[])
        self.wait(lambda: self.state(asset)[0] == "ready")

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
        self.assertEqual((series(asset)[0]["proposals"], config.PROPOSALS), (6, 6))  # utilisé, donc proposé au prochain objet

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
        self.assertEqual(load_json(asset / "archives/reprise_01/request.json")["series"][0]["proposals"], 6)
        self.assertEqual([(one["proposals"], one["subject"]) for one in series(asset)], [(2, "un coffre")])

    def test_series(self):
        """Chaque série garde sa demande. Demandée en plus d'un héros, elle ne touche ni à lui, ni à la suite, ni à la question posée."""
        [coffre] = self.create("Coffre")
        self.order("settings", coffre, changes={"count": 2})
        asked = {"description": "une malle", "mode": "direct", "model": "Nano Banana 2.1", "count": 4, "references": [{"name": "ref.png", "url": PIXEL}]}
        self.assertIn("pas encore", self.order("series", coffre, **asked)["error"])
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        self.assertIn("1 à 8", self.order("series", coffre, **asked | {"count": 9})["error"])
        self.assertEqual(self.order("series", coffre, **asked), {})
        self.wait(lambda: self.question(coffre) == "hero")
        shown = self.shown(coffre)
        self.assertEqual([(s["description"], s["model"], s["count"], len(s["references"])) for s in shown["series"]], [("un objet, Coffre", "Nano Banana 3", 2, 0), ("une malle", "Nano Banana 2.1", 4, 1)])
        self.assertEqual([(h["number"], h["series"]) for h in shown["heroes"]], [(1, 1), (2, 1), (3, 2), (4, 2), (6, 2)])
        self.assertEqual([h["name"] for h in shown["heroes"]][1:], ["Idée <b>2</b>", "Essai 1", "Essai 2", "Essai 4"])

        # Le héros de la première série rend sa description à l'objet : c'est elle qui guide les vues.
        (coffre / "vite").touch()
        self.order("hero", coffre, number=2)
        self.wait(lambda: self.question(coffre) == "drive")
        self.assertIn("arrête-le", self.order("series", coffre, **asked)["error"])
        self.assertEqual((card(coffre)["description"], card(coffre)["references"], origin(coffre)["proposals"]), ("un objet, Coffre", [], 2))
        self.order("drive", coffre)
        self.wait(lambda: self.question(coffre) == "front")
        before = {path: path.read_bytes() for path in coffre.rglob("*") if path.is_file() and path.name not in ("objet.json", "request.json", "ideas.json", "images.json")}
        self.assertEqual(self.order("series", coffre, **asked | {"description": "un coffret", "references": []}), {})
        self.wait(lambda: len(self.shown(coffre)["heroes"]) == 8 and self.idle())
        self.assertEqual((self.question(coffre), self.data()["queue"], card(coffre)["description"]), ("front", [], "un objet, Coffre"))
        self.assertEqual({path: path.read_bytes() for path in before}, before)

        # Arrêtée, elle se reprend ou s'abandonne, et la question revient.
        (coffre / "deconnecte").touch()
        self.order("series", coffre, **asked)
        self.wait(lambda: self.question(coffre) == "login")
        self.assertIn("abandonner", self.order("abandon", coffre)["error"])
        self.order("stop", coffre)
        self.assertEqual((self.state(coffre)[0], self.shown(coffre)["run"]["extra"]), ("stopped", True))
        self.assertEqual(self.order("abandon", coffre), {})
        self.assertEqual((self.question(coffre), len(self.shown(coffre)["heroes"])), ("front", 8))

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
        moved = root.with_name("Ailleurs")
        root.rename(moved)
        self.assertEqual(self.data()["assets"], [])
        self.assertEqual(self.post("open", path=str(moved)), {"project": self.project})
        self.assertEqual(self.data()["asset"]["slug"], coffre.name)

        self.order("auto", moved / "objets" / coffre.name, step=2, enabled=False)
        self.assertEqual(self.data()["asset"]["auto"], [False, True, False, True])
        self.assertIn("error", self.order("auto", moved / "objets" / coffre.name, step=0, enabled=True))

    def test_repartir_d_une_passe(self):
        """Pendant qu'un autre objet calcule : préparé et relancé tout de suite, sans toucher à l'autre."""
        [coffre], [epee] = self.create("Coffre"), self.ready("Épée")
        folder = coffre / "rebuild" / "passes" / "001"
        folder.mkdir(parents=True)
        (folder / "build.py").touch()
        (folder / "measures.json").write_text(json.dumps({"silhouettes": {"hero": 0.9}, "triangles": 12, "pieces_non_etanches": {}}))
        self.compute(epee)
        self.assertIn("n'existe pas", self.order("restart", coffre, **{"pass": 2, "message": ""})["error"])
        self.assertEqual(self.order("restart", coffre, **{"pass": 1, "message": "Affine"}), {})
        self.assertIn("Affine", (coffre / "rebuild" / "reprise.md").read_text())
        self.assertEqual((card(coffre)["version"], card(epee)["version"]), (2, 1))
        self.assertEqual(self.state(epee)[0], "running")

    def test_dupliquer(self):
        """La copie a ses propres fichiers, ne lance rien, et l'original continue de calculer."""
        [coffre] = self.ready("Coffre")
        (coffre / "vite").touch()
        self.compute(coffre)
        self.wait(lambda: self.question(coffre) == "front")
        key = trellis._key(coffre)
        self.assertIn("terminées", self.order("duplicate", coffre, step=3)["error"])
        views_copy = projects.find(self.order("duplicate", coffre, step=2)["asset"])
        self.assertEqual((self.state(views_copy), self.data()["asset"]["name"], views_copy.name in server.queue.jobs), (("ready", None), "Coffre · copie", False))
        self.assertEqual([(views_copy / name).exists() for name in ("hero_cut.png", "trellis", "drive.json", "views")], [True, True, False, False])
        self.assertNotIn("CLAY_SIZE", card(views_copy)["used"])

        self.order("front", coffre, view="front")
        self.wait(lambda: self.question(coffre) == "views")
        self.order("views", coffre, keep=dict.fromkeys(pick_views.VIEWS, 0), redo=[])
        self.wait(lambda: self.state(coffre)[0] == "done")
        before = {path: path.read_bytes() for path in coffre.rglob("*") if path.is_file()}
        copy = projects.find(self.order("duplicate", coffre, step=3)["asset"])
        self.assertEqual((self.state(copy)[0], (copy / "rebuild").exists()), ("ready", False))
        self.order("settings", copy, changes={"agent": "Claude", "agentModel": "claude-opus-5-6"})
        self.order("start", copy, step=3)
        self.wait(lambda: self.state(copy)[0] == "done")
        shutil.rmtree(copy / "views")
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertEqual((card(coffre)["used"]["AGENT"], card(copy)["used"]["AGENT"]), ("codex", "claude"))

        raw_copy = projects.find(self.order("duplicate", coffre, step=1)["asset"])
        self.assertNotIn(trellis._key(raw_copy), (key, trellis._key(coffre)))
        with patch.object(projects.shutil, "disk_usage", lambda _: unittest.mock.Mock(free=0)):
            self.assertIn("place", self.order("duplicate", coffre, step=0)["error"])
        self.assertEqual(len(projects.assets_in(projects.roots()[self.project])), 4)

    def finished(self, name="Coffre"):
        """Un objet au modèle livré."""
        [asset] = self.ready(name)
        (asset / "vite").touch()
        self.compute(asset)
        self.wait(lambda: self.question(asset) == "front")
        self.order("front", asset, view="front")
        self.wait(lambda: self.question(asset) == "views")
        self.order("views", asset, keep=dict.fromkeys(pick_views.VIEWS, 0), redo=[])
        self.wait(lambda: self.state(asset)[0] == "done" and self.idle())
        return asset

    def test_defauts_mal_ecrits(self):
        """Une IA écrit la liste : ce qui se comprend est lu, le reste est ignoré."""
        (self.folder / "defauts.md").write_bytes("""Du texte | libre | avec | des | barres 9
| N° | Priorité | Zone | Attendu | État |
|---|---|---|---|---|
| 1 | 1 | hero 1,2,3,4 | Mollet effilé | à corriger |
  | **2** | **P2** | `left 40,60,200,220` | Rivets | ronds | ** CORRIGÉ ** |
| n°3 | haute | hero 5,6,7,8 | Fente \\| creuse | **Écarté** : absent du héros
| 4 | 3 | top 1,2,3,4 | Bord net | |
| 5 | 1 | trop court |
| ? | 1 | hero | sans numéro | à corriger |
|
""".encode() + b"| 6 | 1 | hero | \xff | non corrig\xc3\xa9 |")
        found = check.defects(self.folder)
        self.assertEqual([tuple(defect.values()) for defect in found], [
            (1, 1, "hero 1,2,3,4", "Mollet effilé", "à corriger", True),
            (2, 2, "left 40,60,200,220", "Rivets | ronds", "CORRIGÉ", False),
            (3, 1, "hero 5,6,7,8", "Fente | creuse", "Écarté : absent du héros", False),
            (4, 3, "top 1,2,3,4", "Bord net", "", True),
            (6, 1, "hero", "\ufffd", "non corrigé", True),
        ])
        self.assertEqual(list(found[0]), ["number", "priority", "zone", "expected", "state", "open"])
        self.assertEqual(check.defects(self.folder / "absent"), [])

    def test_critiques(self):
        """Un ancien objet livré avec deux critiques reste terminé ; un nouveau montre ses trois critiques et leur liste."""
        coffre = self.finished()
        folder = coffre / "rebuild"
        for n in (1, 2):
            (folder / f"critique_{n}.md").write_text(f"# Critique de la passe 00{n}")
        step = lambda: self.shown(coffre)["steps"][3]
        old = self.shown(coffre)
        self.assertEqual((old["steps"][3]["status"], old["steps"][3]["finished"], len(old["critiques"]), old["defects"]), ("done", 6, 2, []))
        page = self.visit()
        page.wait_for_function("data.asset?.critiques.length === 2")
        page.evaluate("ACTIONS.critique()")
        self.assertEqual((page.locator("dialog h3").count(), page.locator(".defects").count()), (2, 0))

        (folder / "model.glb").unlink()  # le même, coupé avant la livraison
        self.assertEqual(step()["tasks"][step()["finished"]], "Dernière critique")
        (folder / "report.md").touch()  # un rapport écrit sans troisième critique : reste le contrôle
        self.assertEqual(step()["tasks"][step()["finished"]], "Contrôle final")
        (folder / "report.md").unlink()
        (folder / "critique_3.md").write_text("Sans numéro")
        (folder / "defauts.md").write_text("| 7 | 1 | hero 1,2,3,4 | Lame <b>fine</b> | à vérifier |")
        new = self.shown(coffre)
        self.assertEqual(step()["tasks"][step()["finished"]], "Rapport de l’agent")
        self.assertEqual([(one["number"], one["pass"]) for one in new["critiques"]], [(1, 1), (2, 2), (3, None)])
        self.assertEqual(new["defects"], [{"number": 7, "priority": 1, "zone": "hero 1,2,3,4", "expected": "Lame <b>fine</b>", "state": "à vérifier", "open": True}])
        page.wait_for_function("data.asset.defects.length === 1")
        page.evaluate("ACTIONS.critique()")
        self.assertIn("Lame <b>fine</b>", page.inner_text(".defects .open"))
        self.assertEqual(self.errors, [])

    def history(self, asset):
        return json.loads(self.get("history?asset=" + asset.name))

    def contents(self, asset):
        """Ses résultats, sans sa fiche ni ses archives."""
        return {path: print for path, print in projects.contents(asset).items() if path.parts[0] not in ("objet.json", "archives", "gpu_rendu")}

    def test_historique(self):
        """Restaurer ramène un ensemble cohérent, archive ce qu'il remplace, et refuse de mélanger deux bruts."""
        coffre = self.finished()
        first = self.contents(coffre)
        copy = projects.find(self.order("duplicate", coffre, **{"pass": 1})["asset"])  # pendant que l'original a déjà son modèle
        self.assertEqual((self.state(copy), len(self.shown(copy)["passes"]), self.shown(copy)["run"]["agent"], (copy / "rebuild/model.glb").exists()), (("ready", None), 1, "ChatGPT", False))
        self.assertEqual(self.shown(copy)["run"]["reference"], self.shown(coffre)["run"]["reference"])
        self.assertIn("passe 009", self.order("duplicate", coffre, **{"pass": 9})["error"])
        self.assertEqual(self.contents(coffre), first)
        self.order("start", copy, step=3)
        self.wait(lambda: self.state(copy)[0] == "done")

        # Les vues sont refaites, puis le brut : les vues d'avant n'iront plus avec le nouveau.
        self.order("rerun", coffre, step=2, settings={"agent": "Claude", "agentModel": "claude-opus-5-6"})
        self.wait(lambda: self.question(coffre) == "front")
        self.order("rerun", coffre, step=1)
        self.wait(lambda: self.question(coffre) == "drive")
        self.order("drive", coffre)
        self.wait(lambda: self.question(coffre) == "front")
        (coffre / "trellis/trellis2_1024/raw.glb").write_bytes(b"autre brut")
        two, one = self.history(coffre)
        self.assertEqual((one["steps"], one["passes"], one["model"], one["used"]["agent"], two["steps"]), ([2, 3], 1, True, "ChatGPT", [1, 2]))
        self.assertIn("autre brut 3D. Restaure d'abord la reprise 02", one["blocker"])
        self.assertEqual(self.get(one["picture"])[:4], b"RIFF")
        before = self.contents(coffre)
        self.assertIn("autre brut", self.order("restore", coffre, archive=one["id"])["error"])
        self.assertIn("n'existe plus", self.order("restore", coffre, archive="../..")["error"])
        self.assertEqual(self.contents(coffre), before)

        self.assertEqual(self.order("restore", coffre, archive=two["id"]), {})
        self.wait(self.idle)
        self.assertEqual((self.state(coffre)[0], len(self.history(coffre))), ("stopped", 2))
        real = Path.rename

        def cut(path, target):  # coupé entre deux écritures : la même demande termine le travail
            if path.name == "rebuild" and "archives" in path.parts:
                raise OSError("disque débranché")
            return real(path, target)
        with patch.object(Path, "rename", cut):
            self.assertIn("débranché", self.order("restore", coffre, archive=one["id"])["error"])
        self.assertEqual(self.order("restore", coffre, archive=one["id"]), {})
        self.assertEqual((self.contents(coffre), self.state(coffre)[0], card(coffre)["used"]["AGENT"], self.idle()), (first, "done", "codex", True))
        self.assertFalse(any(one["id"] == "reprise_01" and one["steps"] == [2, 3] for one in self.history(coffre)))

        # Un autre héros, puis l'ancien : sa galerie est restée, et son choix revient avec toute la suite.
        [epee] = self.create("Épée")
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee) == "hero")
        (epee / "vite").touch()
        self.order("hero", epee, number=1)
        self.wait(lambda: self.question(epee) == "drive")
        self.order("drive", epee)
        self.wait(lambda: self.question(epee) == "front")
        before = self.contents(epee)
        self.order("hero", epee, number=2)
        self.wait(lambda: self.question(epee) == "drive")  # l'objet calcule : il est interrompu
        [archive] = self.history(epee)
        self.assertEqual((archive["steps"], archive["blocker"]), ([0, 1, 2], None))
        self.assertEqual(self.order("restore", epee, archive=archive["id"]), {})
        self.assertEqual((self.contents(epee), self.shown(epee)["run"]["hero"], self.data()["queue"]), (before, 1, []))
        [archive] = self.history(epee)
        (epee / "proposals/02.png").write_bytes(b"une autre image")
        self.assertIn("galerie", self.order("restore", epee, archive=archive["id"])["error"])

    def test_corbeille(self):
        """Retirer un objet le sort de la file ; le restaurer le remet à sa place sans rien relancer. Un groupe garde ses variantes, ou part avec."""
        coffre, epee, canon = self.ready("Coffre", "Épée", "Canon")
        group, one, two = self.create("Groupe", "Une", "Deux")
        projects.update(group, group=True)
        for child in (one, two):
            projects.update(child, parent=group.name)
        self.order("edit", epee, changes={"folder": "Armes"})
        self.compute(coffre)
        self.order("start", epee, step=1)
        self.assertIn("en cours", self.order("trash", coffre)["error"])
        self.assertEqual(self.order("trash", epee), {})
        lines = {a["slug"]: a for a in self.data()["assets"]}
        self.assertEqual((self.data()["queue"], lines[epee.name]["trashed"], lines[canon.name]["trashed"], epee.exists()), ([], True, False, False))
        self.assertIn("n'existe pas", self.order("start", projects.find(epee.name, projects.TRASH), step=1)["error"])
        self.order("stop", coffre)
        self.wait(self.idle)
        self.assertEqual(self.order("untrash", projects.find(epee.name, projects.TRASH)), {})
        self.assertEqual((self.state(epee)[0], self.shown(epee)["folder"], self.data()["queue"], self.idle()), ("ready", "Armes", [], True))

        everyone = lambda: {(a["name"], a["parent"] and "groupe", a["trashed"]) for a in self.data()["assets"]} - {(n, None, False) for n in ("Coffre", "Épée", "Canon")}
        self.order("trash", group, variants=False)
        self.assertEqual(everyone(), {("Groupe", None, True), ("Une", None, False), ("Deux", None, False)})
        self.order("untrash", projects.find(group.name, projects.TRASH))
        whole = {("Groupe", None, False), ("Une", "groupe", False), ("Deux", "groupe", False)}
        self.assertEqual(everyone(), whole)
        self.order("trash", one)
        self.order("trash", group, variants=True)
        self.assertEqual({trashed for *_, trashed in everyone()}, {True})
        self.order("untrash", projects.find(group.name, projects.TRASH))
        self.assertEqual({name for name, _, trashed in everyone() if trashed}, {"Une"})  # partie avant lui
        root = projects.roots()[self.project]
        (coffre / "archives/reprise_01/rebuild").mkdir(parents=True)
        (coffre / "archives/reprise_01/rebuild/model.glb").write_bytes(b"0" * 1000)
        sizes = json.loads(self.get("storage?project=" + self.project))
        self.assertEqual((sizes["archives"], sizes["trashed"], sizes["assets"]), (1000, 1, [{"asset": coffre.name, "archives": 1000}]))
        self.assertEqual((self.order("purge", coffre), self.post("emptyTrash", project=self.project)), ({}, {}))
        sizes = json.loads(self.get("storage?project=" + self.project))
        self.assertEqual((sizes["archives"], sizes["trash"], (root / "corbeille").exists(), len(projects.assets_in(root))), (0, 0, False, 5))

    def test_deplacer(self):
        """Pendant la copie, rien ne change ni ne démarre dans ce projet ; ensuite, sa file repart."""
        [coffre] = self.ready("Coffre")
        root, target = projects.roots()[self.project], self.folder / "disque" / "Forge"
        self.compute(coffre)
        self.assertIn("en cours", self.post("relocate", project=self.project, path=str(target))["error"])
        self.order("stop", coffre)
        real, answers = projects.shutil.copytree, []

        def copy(source, *args, **options):
            if source == root:
                answers.append(self.order("edit", coffre, changes={"name": "Perdu"}))
                self.assertEqual(self.data()["asset"]["name"], "Coffre")
            return real(source, *args, **options)
        with patch.object(projects.shutil, "copytree", copy):
            self.assertEqual(self.post("relocate", project=self.project, path=str(target)), {"old": str(root)})
        self.assertIn("déplacement", answers[0]["error"])
        self.assertEqual((projects.find(coffre.name).parent.parent, self.data()["asset"]["slug"], root.exists()), (target, coffre.name, True))
        self.assertEqual((self.post("removeOld", project=self.project), root.exists()), ({}, False))
        self.assertEqual(self.order("edit", projects.find(coffre.name), changes={"name": "Coffret"}), {})

    def test_export(self):
        """Une copie du modèle livré qui a échoué se refait seule."""
        coffre = self.finished()
        self.assertIsNone(self.shown(coffre)["run"]["exported"])
        self.assertIn("dossier de sortie", self.order("export", coffre)["error"])
        output = self.folder / "Modèles"
        self.post("project", project=self.project, output=str(output))
        self.assertFalse(self.shown(coffre)["run"]["exported"])
        self.assertEqual(self.order("export", coffre), {})
        self.assertEqual(([path.read_bytes() for path in output.iterdir()], self.shown(coffre)["run"]["exported"]), ([b"glTF"], True))

    def test_variantes(self):
        """Trois images de deux séries font trois objets indépendants, dans un groupe qui garde la galerie. Rien ne part tout seul."""
        [coffre] = self.create("Coffre")
        self.order("settings", coffre, changes={"count": 2, "faces": 5000})
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        self.order("series", coffre, description="une malle", mode="direct", model="Nano Banana 3", count=4, references=[{"name": "ref.png", "url": PIXEL}])
        self.wait(lambda: self.question(coffre) == "hero")
        root = projects.roots()[self.project]

        def variants(asset, *numbers, enqueue=False):
            return self.order("variants", asset, choices=[{"number": n, "name": f"Variante {n}"} for n in numbers], enqueue=enqueue)
        self.assertIn("existe pas", variants(coffre, 1, 5)["error"])  # oubliée par Flow
        real_take = server.pick.take

        def take(source, number, copy):
            real_take(source, number, copy)
            if number == 2:
                raise OSError("disque plein")
        with patch.object(server.pick, "take", take):
            self.assertIn("disque plein", variants(coffre, 1, 2)["error"])
        self.assertEqual(([a.name for a in (root / "objets").iterdir()], card(coffre)["group"]), ([coffre.name], False))  # tout ou rien
        self.assertEqual(variants(coffre, 1, 3, 6), {"asset": coffre.name})
        group, *children = projects.assets_in(root)
        one, three, six = children
        lines = self.data()["assets"]
        self.assertEqual([(a["group"], a["parent"], a["thumb"], [s["status"] for s in a["steps"]][0]) for a in lines], [(True, None, "p1", "done"), *((False, coffre.name, p, "ready") for p in ("p1", "p3", "p6"))])
        self.assertEqual([card(a)["description"] for a in children], ["un objet, Coffre", "une malle", "une malle"])
        self.assertEqual([len(card(a)["references"]) for a in children], [0, 1, 1])
        self.assertEqual([[h["name"] for h in self.shown(a)["heroes"]] for a in children], [["Idée <b>1</b>"], ["Essai 1"], ["Essai 4"]])
        self.assertEqual((settings.of(six)["faces"], self.data()["queue"]), (5000, []))
        self.assertFalse({a.name for a in children} & server.queue.jobs.keys())  # rien ne part tout seul
        self.assertIn("groupe", self.order("hero", group, number=1)["error"])

        # Lancées séparément. En supprimer une, changer l'autre ou perdre le groupe ne casse rien.
        self.order("start", three, step=0)
        self.wait(lambda: self.question(three) == "drive")
        self.assertEqual([self.state(a)[0] for a in (one, six)], ["ready", "ready"])
        shutil.rmtree(one)
        self.order("settings", six, changes={"faces": 9000})
        self.assertEqual((settings.of(three)["faces"], self.state(three)[0]), (5000, "waiting"))

        # Le groupe demande une série pendant que ses variantes calculent.
        self.order("series", group, description="un coffret", mode="ideas", model="Nano Banana 3", count=2, references=[])
        self.wait(lambda: len(self.shown(group)["heroes"]) == 7 and self.state(group)[0] == "done")
        self.assertEqual((self.question(three), [s["name"] for s in self.shown(group)["steps"]]), ("drive", ["Héros 2D"]))
        self.assertEqual(variants(group, 7, enqueue=True), {"asset": group.name})
        seven = projects.assets_in(root)[-1]
        self.wait(lambda: self.state(seven) == ("queued", "Colab occupé par « Variante 3 »"))
        self.order("dequeue", seven)

        # Un objet qui a déjà un héros reste intact, même en plein calcul : il rejoint le groupe créé autour de lui.
        [epee] = self.create("Épée")
        self.order("settings", epee, changes={"count": 4})
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee) == "hero")
        self.order("stop", three)
        self.order("hero", epee, number=2)
        self.wait(lambda: self.question(epee) == "drive")
        around = projects.find(variants(epee, 4)["asset"])
        self.assertEqual((self.question(epee), projects.group_of(epee), len(self.shown(around)["heroes"]), self.shown(around)["run"]["hero"]), ("drive", around, 3, None))
        self.assertEqual(variants(epee, 2), {"asset": around.name})  # pas un second groupe
        shutil.rmtree(around)
        self.assertEqual({(a["name"], a["parent"]) for a in self.data()["assets"][-3:]}, {("Épée", None), ("Variante 4", None), ("Variante 2", None)})

    def test_imports(self):
        """Un fichier est vérifié avant de remplacer quoi que ce soit, l'ancien résultat est archivé, et rien ne démarre."""
        def picture(mode, color):
            content = io.BytesIO()
            Image.new("RGBA", (40, 30), color).convert(mode).save(content, "PNG")
            return {"name": "Mon héros.png", "url": "data:image/png;base64," + base64.b64encode(content.getvalue()).decode()}

        def glb(document, cut=0):
            document = json.dumps(document).encode()
            content = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(document), len(document), b"JSON") + document
            return {"name": "brut.glb", "url": "data:model/gltf-binary;base64," + base64.b64encode(content[:len(content) - cut]).decode()}
        opaque = picture("RGB", "red")
        image = Image.new("RGBA", (40, 30))
        image.paste("red", (10, 10, 30, 20))
        content = io.BytesIO()
        image.save(content, "PNG")
        cut = {"name": "détouré.png", "url": "data:image/png;base64," + base64.b64encode(content.getvalue()).decode()}
        good = glb({"meshes": [{}], "buffers": [{"byteLength": 0}]})

        # Le brut d'abord, sur un brouillon : il attend un héros.
        [coffre] = self.create("Coffre")
        self.order("edit", coffre, changes={"description": ""})
        before = card(coffre)
        for order, file, reason in (
            ("importRaw", glb({}), "aucun modèle"), ("importRaw", glb({"meshes": [{}]}, cut=1), "incomplet"), ("importRaw", opaque, "lisible"),
            ("importRaw", glb({"meshes": [{}], "buffers": [{"uri": "a.bin"}]}), "a.bin"),
            ("importHero", good, "brut.glb"), ("importHero", picture("RGBA", (0, 0, 0, 0)), "transparente"),
        ):
            self.assertIn(reason, self.order(order, coffre, file=file, description="")["error"])
        self.assertEqual((card(coffre), [p.name for p in coffre.iterdir()]), (before, ["objet.json"]))
        self.assertEqual(self.order("importRaw", coffre, file=good), {})
        self.assertEqual((self.state(coffre)[0], self.shown(coffre)["run"]["raw"]["name"], self.shown(coffre)["steps"][1]["status"]), ("draft", "brut.glb", "done"))
        self.assertEqual(self.get(self.shown(coffre)["run"]["raw"]["url"])[:4], b"glTF")
        self.assertEqual(self.order("importHero", coffre, file=cut, description=" un coffre "), {})
        shown = self.shown(coffre)
        self.assertEqual((self.state(coffre)[0], shown["steps"][2]["status"], shown["steps"][0]["summary"], shown["description"]), ("ready", "ready", "Image importée", "un coffre"))
        with Image.open(coffre / "hero_cut.png") as kept, Image.open(coffre / "hero.png") as white:
            self.assertEqual((kept.getpixel((0, 0))[3], white.mode, white.getpixel((0, 0)), white.getpixel((15, 15))), (0, "RGB", (255, 255, 255), (255, 0, 0)))
        self.assertFalse(server.queue.jobs)
        self.order("start", coffre, step=2)
        self.wait(lambda: self.question(coffre) == "front")  # ni détourage ni Colab

        # Sur un objet avancé : les propositions restent, la suite est archivée, et l'image importée se rechoisit.
        [epee] = self.create("Épée")
        self.order("settings", epee, changes={"count": 2})
        (epee / "vite").touch()
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee) == "hero")
        self.order("hero", epee, number=1)
        self.wait(lambda: self.question(epee) == "drive")
        self.order("drive", epee)
        self.wait(lambda: self.question(epee) == "front")
        self.assertEqual(self.order("importHero", epee, file=opaque, description=""), {})
        self.assertEqual((self.state(epee), self.shown(epee)["run"]["hero"], card(epee)["description"]), (("ready", None), 3, "un objet, Épée"))
        self.assertEqual({p.name for p in (epee / "archives/reprise_01").iterdir()}, {"trellis", "drive.json", "views", "hero.png", "hero_cut.png", "reglages.json", "origine.json"})
        self.assertEqual([(h["name"], h["series"]) for h in self.shown(epee)["heroes"]][2], ("Mon héros", 2))
        self.order("start", epee, step=0)
        self.wait(lambda: self.question(epee) == "drive")  # détouré, puis Auto
        self.assertEqual(self.order("series", epee, description="x", mode="ideas", model="Nano Banana 3", count=2, references=[]).keys(), {"error"})
        self.order("stop", epee)
        self.order("series", epee, description="une autre épée", mode="ideas", model="Nano Banana 3", count=2, references=[])
        self.wait(lambda: len(self.shown(epee)["heroes"]) == 5)
        self.assertEqual([h["name"] for h in self.shown(epee)["heroes"]][3:], ["Idée <b>4</b>", "Idée <b>5</b>"])
        self.assertIsNone(origin(epee)["image_model"])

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
        self.wait(self.idle)
        self.order("auto", asset, step=2, enabled=True)
        self.assertEqual((steps()[2], self.idle()), ("ready", True))
        self.assertNotIn("AGENT", card(asset)["used"])

    def install_flux(self):
        """Les vrais appels, vers de faux programmes : ni modèle, ni carte graphique."""
        folder = self.folder / "flux"
        for name in ("sd.cpp/sd-server", "llama.cpp/llama-b13665/llama-server", *(f"modeles/{one}" for one in (config.FLUX_TRANSLATOR, *(file for model in config.FLUX_MODELS.values() for file in model["files"].values())))):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(FLUX.format(python=sys.executable))
            (folder / name).chmod(0o755)
        config.FLUX_DIR, config.DATA = folder, self.folder  # remis en place par setUp
        memory = patch.object(flux, "_free_memory", lambda: self.memory)
        memory.start()
        self.addCleanup(memory.stop)
        self.addCleanup(flux.stop)

    memory = 8000  # Mo libres sur la carte

    def draw(self, prompt="un phare", **changes):
        return self.post("flux", **{"prompt": prompt, "style": "Argile", "diversity": 50, "reference": None} | changes)

    def load(self, model="SDXL Lightning"):
        self.assertEqual(self.post("fluxLoad", model=model), {})
        self.wait(lambda: self.data()["flux"]["state"] == "ready")

    def test_flux(self):
        """Une image par demande, des favoris qui restent, et la carte rendue à la pipeline."""
        self.install_flux()
        self.assertIn("Aucun modèle", self.draw()["error"])  # rien ne se charge tout seul
        self.assertIn("error", self.post("fluxLoad", model="Autre"))
        self.memory = 100
        self.assertIn("Go libres", self.post("fluxLoad", model="SD-Turbo")["error"])
        self.memory = 8000
        for model in config.FLUX_MODELS:  # chacun remplace le précédent
            self.load(model)
            self.assertEqual((self.data()["flux"]["model"], len(flux._running)), (model, 2))
            self.assertIn("name", self.draw())
        for wrong in ({"prompt": " "}, {"style": "Autre"}, {"diversity": 101}, {"diversity": "50"}, {"reference": {"name": "a", "url": "data:,rien"}}):
            self.assertIn("error", self.draw(**wrong), wrong)
        first, second = self.draw()["name"], self.draw(reference={"name": "a.png", "url": PIXEL})["name"]
        colors = [Image.open(io.BytesIO(self.get("feed/" + name))).convert("RGB").getpixel((4, 4)) for name in (first, second)]
        self.assertTrue(colors[0][0] > 200 and colors[1][2] > 200, colors)  # la seconde suit sa référence
        self.assertEqual(self.post("fluxFavorite", name=first, favorite=True), {})
        with patch.object(config, "FLUX_KEEP", 1):
            third = self.draw()["name"]
        self.assertEqual(json.loads(self.get("favorites")), [first])
        self.assertEqual(json.loads(self.get("feed")), [{"name": first, "favorite": True}, {"name": third, "favorite": False}])
        self.get("feed/" + first), self.get("feed/" + third)
        for gone in (second, "..%2Fprojets.json"):
            with self.assertRaises(urllib.error.HTTPError) as refused:
                self.get("feed/" + gone)
            refused.exception.close()
        self.assertIn("error", self.post("fluxFavorite", name="../projets.json", favorite=True))
        # Une image se dessine quand un objet a besoin de la carte : c'est lui qui passe.
        answers = []
        drawing = threading.Thread(target=lambda: answers.append(self.draw("lent")))
        drawing.start()
        self.wait(lambda: flux._drawing.locked())
        asset = self.uncut("lampe")[0]
        self.assertEqual(self.order("start", asset, step=0), {})
        drawing.join(10)
        self.assertIn("n'est plus chargé", answers[0]["error"])
        self.assertEqual((self.data()["flux"]["state"], self.post("fluxLoad", model="SD-Turbo")), ("off", {"error": flux.BUSY}))
        self.order("stop", asset)
        self.assertEqual(self.data()["flux"]["state"], "off")
        self.load()
        self.assertEqual(self.post("fluxUnload"), {})
        self.assertEqual((flux._running, self.data()["flux"]["state"]), ({}, "off"))
        (config.FLUX_DIR / "sd.cpp" / "sd-server").write_text("#!/bin/false")  # il tombe au chargement
        self.assertEqual(self.post("fluxLoad", model="SD-Turbo"), {})
        self.wait(lambda: "n'a pas pu se charger" in self.data()["flux"]["error"])
        asked = []
        with patch.object(flux.gemini, "ask", lambda prompt, *_: asked.append(prompt) or {"prompt": " un grand\nphare "}):  # jamais le vrai agy
            self.assertEqual(self.post("fluxPrompt", prompt="un phare"), {"prompt": "un grand phare"})
            self.assertIn("error", self.post("fluxPrompt", prompt=" "))
        self.assertTrue(len(asked) == 1 and asked[0].endswith("un phare"))

    def test_flux_veille(self):
        self.install_flux()
        for value in (True, -1, 200, "5"):
            self.assertIn("error", self.post("fluxIdle", minutes=value))
        self.load()
        old = flux._running.copy()
        token = self.data()["flux"]["instance"]
        self.post("fluxIdle", minutes=0)
        flux._idle_since -= 400
        self.assertTrue(flux._check_idle(old))
        self.load("SD-Turbo")
        self.assertFalse(flux._check_idle(old))
        self.assertIn("error", self.draw(instance=token))
        self.assertIn("error", self.post("fluxUnload", instance=token))
        self.assertEqual(self.data()["flux"]["minutes"], 0)
        self.post("fluxIdle", minutes=1)
        answers = []
        worker = threading.Thread(target=lambda: answers.append(self.draw("lent")))
        worker.start()
        self.wait(lambda: flux._drawing.locked())
        flux._idle_since -= 65
        self.assertTrue(flux._check_idle(flux._running.copy()))
        self.assertIn("déjà", self.draw()["error"])
        self.post("fluxUnload")
        worker.join(5)
        self.assertIn("error", answers[0])
        self.load()
        flux._idle_since -= 65
        self.wait(lambda: self.data()["flux"]["state"] == "off")
        self.assertIn("inactivité", self.data()["flux"]["reason"])
        self.assertFalse(flux._running)

    def test_page_flux_series(self):
        self.install_flux()
        self.load()
        start = self.data()["flux"]["session"]
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.fill(".feed textarea", "Un phare")
        page.click(".performanceFlux")
        page.select_option(".idleFlux", "10")
        self.wait(lambda: self.data()["flux"]["minutes"] == 10)
        for width in (360, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            self.assertTrue(page.evaluate("$('.feed').scrollWidth <= $('.feed').clientWidth"), width)
        total = 0
        for limit in (1, 4):
            page.select_option(".limitFlux", str(limit))
            page.click(".toggleRun")
            total += limit
            expect(page.locator(".feedStatus")).to_contain_text("Série terminée")
            expect(page.locator(".tileFlux")).to_have_count(total)
        stats = self.data()["flux"]["session"]
        self.assertEqual(stats["images"] - start["images"], total)
        self.assertGreater(stats["seconds"], start["seconds"])
        self.assertEqual(stats["bytes"] - start["bytes"], sum(p.stat().st_size for p in (self.folder / "flux").glob("*.webp")))
        page.reload()
        expect(page.locator(".limitFlux")).to_have_value("4")
        expect(page.locator(".toggleRun")).to_contain_text("Démarrer")
        page.click(".performanceFlux")
        expect(page.locator(".idleFlux")).to_have_value("10")
        expect(page.locator(".sessionFlux")).to_contain_text("im/min")
        with patch.object(flux, "_ask", side_effect=RuntimeError("incident simulé")):
            page.click(".toggleRun")
            expect(page.locator(".feedStatus")).to_contain_text("incident simulé")
        self.assertEqual(self.data()["flux"]["session"], stats)
        page.click(".toggleRun")
        expect(page.locator(".tileFlux")).to_have_count(total + 4)
        expect(page.locator(".feedStatus")).to_contain_text("Série terminée")
        self.assertFalse(self.errors)

    def test_page_flux_arriere_plan(self):
        self.install_flux()
        self.load()
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.fill(".feed textarea", "Un phare")
        page.select_option(".limitFlux", "10")
        original = flux._ask
        release = threading.Event()

        def wait(*args):
            if args[0] == "image":
                release.wait(10)
            return original(*args)

        with patch.object(flux, "_ask", wait):
            page.click(".toggleRun")
            self.wait(lambda: flux._drawing.locked())
            page.click(".onlyFav")
            page.click(".onlyFav")
            page.click('nav a[href="#suivi"]')
            expect(page.locator(".fluxMonitor")).to_be_visible()
            page.click('nav a[href="#atelier"]')
            page.click('nav a[href="#pipeline"]')
            page.click(".fluxMonitor button:first-of-type")
            self.wait(lambda: self.data()["flux"]["series"]["state"] == "pausing")
            release.set()
            expect(page.locator(".fluxMonitor")).to_have_count(0)
            page.click('nav a[href="#flux"]')
            expect(page.locator(".tileFlux")).to_have_count(1)
            expect(page.locator(".feedStatus")).to_contain_text("1 / 10")
        page.click(".toggleRun")
        page.click('nav a[href="#suivi"]')
        self.wait(lambda: self.data()["flux"]["series"]["state"] == "done")
        page.click('nav a[href="#flux"]')
        expect(page.locator(".tileFlux")).to_have_count(10)
        page.fill(".feed textarea", "lent")
        page.click(".toggleRun")
        self.wait(lambda: flux._drawing.locked())
        page.click('nav a[href="#suivi"]')
        page.click(".fluxMonitor button:last-child")
        self.wait(lambda: not flux._running)
        page.click('nav a[href="#flux"]')
        expect(page.locator(".loadModel")).to_have_text("Charger")
        expect(page.locator(".tileFlux")).to_have_count(10)
        self.assertFalse(self.errors)

    def test_page_flux_infini(self):
        """Dépasse plusieurs écrans sans défiler, puis accepte la pause depuis une autre page."""
        self.install_flux()
        self.load()
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.fill(".feed textarea", "Un phare")
        page.select_option(".limitFlux", "0")
        original = flux._ask
        release = threading.Event()

        def wait(*args):
            if args[0] == "image" and flux.status()["series"]["count"] >= 40:
                release.wait(12)
            return original(*args)

        with patch.object(flux, "_ask", wait):
            page.click(".toggleRun")
            self.wait(lambda: self.data()["flux"]["series"]["count"] >= 40)
            page.reload()
            expect(page.locator(".toggleRun")).to_contain_text("Pause")
            expect(page.locator(".feedStatus")).to_contain_text("40 / ∞")
            page.close()
            page = self.visit()
            page.click(".fluxMonitor button:first-of-type")
            self.wait(lambda: self.data()["flux"]["series"]["state"] == "pausing")
            release.set()
            page.click('nav a[href="#flux"]')
            expect(page.locator(".tileFlux")).to_have_count(41)
            expect(page.locator(".feedStatus")).to_contain_text("41 / ∞")
            expect(page.locator(".toggleRun")).to_contain_text("Reprendre")
            page.click(".stopFlux")
            self.wait(lambda: not flux._running)
        self.assertFalse(self.errors)

    def test_flux_serie_unique(self):
        self.install_flux()
        self.load()
        instance = self.data()["flux"]["instance"]
        for value in (True, -1, 3, None, "0"):
            self.assertIn("error", self.draw(limit=value, instance=instance))
        self.assertEqual(self.draw(limit=0, seed=3, instance=instance), {})
        self.wait(lambda: self.data()["flux"]["series"]["state"] == "done")
        old = self.data()["flux"]["series"]
        self.assertEqual(old["count"], 1)
        self.assertEqual(self.draw("lent", limit=4, instance=instance), {})
        self.wait(lambda: flux._drawing.locked())
        self.assertIn("error", self.draw(limit=1, instance=instance))
        self.assertIn("error", self.draw())
        for order in ("fluxPause", "fluxResume", "fluxUnload"):
            self.assertIn("error", self.post(order, series=old["id"], instance=instance))
        asset = self.uncut("lampe")[0]
        self.assertEqual(self.order("start", asset, step=0), {})
        self.wait(lambda: not flux._drawing.locked())
        self.assertIsNone(self.data()["flux"]["series"])
        self.assertEqual(self.data()["flux"]["state"], "off")
        self.order("stop", asset)
        self.assertEqual(len(json.loads(self.get("feed"))), 1)

    def test_flux_creativite(self):
        self.install_flux()
        self.load("SD-Turbo")
        for value in (-1, 2**31, True, "2", 0.5):
            self.assertIn("error", self.draw(seed=value))
        self.assertIn("error", self.draw(replay="../conf.json"))
        for title, description in (("Argile", "gris"), (" ", "gris"), ("Test", ""), ("Test", "a" * 321)):
            self.assertIn("error", self.post("fluxStyle", title=title, description=description))
        self.post("fluxStyle", title=" Papier ", description="origami")
        self.assertIn("error", self.post("fluxStyle", title="papier", description="pâle"))
        self.assertEqual(json.loads(self.get("feed-styles"))["styles"], {"Papier": "origami"})
        settings = dict(prompt="blue robot", seed=0, style="Papier", diversity=100)
        one = self.draw(**settings)
        params = one["meta"]["parameters"]
        self.assertEqual(params, self.draw(**settings)["meta"]["parameters"])
        self.assertEqual(params["seed"], 0)
        self.assertIn("origami", params["prompt"])
        self.assertIn("blue robot, origami", self.draw(**(settings | {"diversity": 0}))["meta"]["parameters"]["prompt"])
        self.assertTrue(any(word in params["prompt"] for word in flux.ACCENTS["robot|vehicle|car|ship|train|machine"]))
        self.assertFalse(any(word in params["prompt"] for word in flux.DRIFT[1][1]))
        self.post("fluxStyle", title="Papier", description="kraft", update=True)
        self.assertIn("kraft", self.draw(**settings)["meta"]["parameters"]["prompt"])
        self.assertEqual(params, self.draw(**settings, replay=one["name"])["meta"]["parameters"])
        self.assertIn("error", self.draw(replay=one["name"], seed=1))

    def test_flux_qwen(self):
        self.install_flux()
        self.load("SD-Turbo")
        real_ask = flux._ask
        calls = []

        def ask(name, route, body):
            if "response_format" not in body:
                return real_ask(name, route, body)
            self.assertEqual((name, route), ("texte", "v1/chat/completions"))
            calls.append(body)
            return {"choices": [{"message": {"content": json.dumps({"detail": "tiny amber lights"})}}]}

        with patch.object(flux, "_ask", ask):
            self.assertIn("error", self.draw(qwen="oui"))
            self.assertEqual(self.draw(qwen=True, diversity=0)["meta"]["drift"], "off")
            self.assertEqual(self.draw()["meta"]["drift"], "rules")
            self.assertFalse(calls)
            settings = dict(qwen=True, seed=0, reference={"name": "a.png", "url": PIXEL})
            first = self.draw(**settings)
            meta = first["meta"]
            self.assertEqual(meta["drift"], "qwen")
            self.assertIn("tiny amber lights", meta["parameters"]["prompt"])
            self.assertEqual(calls[0]["seed"], 0)
            self.assertIn("silhouette", calls[0]["messages"][0]["content"])
            self.assertEqual(self.draw(**settings, replay=first["name"])["meta"]["parameters"], meta["parameters"])
            self.assertEqual(len(calls), 1)
        # Le double de Qwen répète le JSON du sujet sans proposer de détail.
        fallback = self.draw(**settings)["meta"]
        self.assertEqual(fallback["drift"], "fallback")
        self.assertEqual(fallback["parameters"], self.draw(**(settings | {"qwen": False}))["meta"]["parameters"])
        with patch.object(flux, "_creative_detail", side_effect=RuntimeError("indisponible")):
            self.assertEqual(self.draw(**settings)["meta"]["drift"], "fallback")

    def test_flux_variations(self):
        self.install_flux()
        ref = {"name": "a.png", "url": PIXEL}
        for name in config.FLUX_MODELS:
            self.load(name)
            with patch.object(flux, "_ask", wraps=flux._ask) as ask:
                one = self.draw(reference=ref, seed=42)
                _, route, request = ask.call_args.args
            self.assertEqual(route, "sdapi/v1/img2img")
            self.assertEqual("extra_images" in request, name.startswith("FLUX.2"))
            self.assertTrue(request["init_images"])
            if "extra_images" in request:
                self.assertEqual(request["extra_images"], request["init_images"])
            params = one["meta"]["parameters"]
            self.assertNotIn("extra_images", params)
            self.assertGreaterEqual(params["steps"] * params["denoising_strength"], 1)
            free = self.draw(reference=ref, seed=42, diversity=100)
            self.assertGreater(free["meta"]["parameters"]["denoising_strength"], params["denoising_strength"])
            self.assertIn("error", self.draw(replay=one["name"], seed=42))
            self.assertEqual(params, self.draw(reference=ref, replay=one["name"], seed=42)["meta"]["parameters"])
        with patch.object(flux, "_features", return_value=set()):
            self.assertFalse(self.data()["flux"]["models"][0]["reference"])
            self.assertIn("error", self.draw(reference=ref))
        with patch.object(flux, "_features", return_value={"init_images"}):
            self.assertEqual(self.draw(reference=ref)["meta"]["mode"], "init_images")
            self.assertIn("error", self.draw(reference=ref, replay=one["name"], seed=42))

    def test_page_flux_creativite(self):
        self.install_flux()
        self.load("SD-Turbo")
        first = self.draw("Petit robot")
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.click(".openFlux")
        page.click(".variationFlux")
        expect(page.locator(".feed textarea")).to_have_value("Petit robot")
        expect(page.locator(".variety input")).to_have_value("20")
        expect(page.locator(".refFile img")).to_be_visible()
        page.click(".stylesFlux")
        for width in (360, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 850})
            for selector in (".feed", ".fluxStyles .dbody"):
                self.assertTrue(page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth"), (width, selector))
        page.fill(".styleEdit input", "Papier")
        page.fill(".styleEdit textarea", "origami")
        page.click(".saveStyle")
        expect(page.locator("[aria-label=Style]")).to_have_value("Papier")
        page.fill(".seedFlux", "-1")
        expect(page.locator(".toggleRun")).to_be_disabled()
        page.check(".qwenFlux")
        page.fill(".seedFlux", "0")
        page.reload()
        expect(page.locator(".qwenFlux")).to_be_checked()
        expect(page.locator(".seedFlux")).to_have_value("0")
        expect(page.locator("[aria-label=Style]")).to_have_value("Papier")
        page.click(".toggleRun")
        expect(page.locator(".tileFlux")).to_have_count(2)
        expect(page.locator(".toggleRun")).to_contain_text("Reprendre")
        second = json.loads(self.get("feed?details=1"))[-1]["meta"]
        self.assertEqual(self.get("feed-reference/" + second["reference"]), self.get("feed/" + first["name"]))
        self.assertEqual(second["parent"], first["name"])
        self.assertEqual(second["drift"], "fallback")
        self.assertEqual(second["parameters"]["seed"], 0)
        page.click(".stylesFlux")
        expect(page.locator(".styleCards [aria-pressed=true] img")).to_be_visible()
        page.keyboard.press("Escape")
        page.click('[data-index="1"] .openFlux')
        page.click(".reuseFlux")
        page.click(".toggleRun")
        expect(page.locator(".tileFlux")).to_have_count(3)
        self.assertEqual(json.loads(self.get("feed?details=1"))[-1]["meta"]["parameters"], second["parameters"])
        page.click(".lockFlux")
        expect(page.locator(".seedFlux")).to_have_value("")
        self.assertFalse(self.errors)

    def test_flux_bibliotheque(self):
        """Une fiche survit au déplacement. Seules les références devenues inutiles disparaissent."""
        self.install_flux()
        self.load("SD-Turbo")
        ref = {"name": "a.png", "url": PIXEL}
        first, second = [self.draw("Un dirigeable", reference=ref) for _ in range(2)]
        meta = first["meta"]
        name = first["name"]
        self.assertEqual((meta["prompt"], meta["model"], meta["style"], meta["diversity"]), ("Un dirigeable", "SD-Turbo", "Argile", 50))
        self.assertIn("Un dirigeable", meta["parameters"]["prompt"])
        self.assertIsInstance(meta["parameters"]["seed"], int)
        self.assertNotIn("init_images", meta["parameters"])
        self.assertGreaterEqual(meta["seconds"], 0)
        url = "feed-reference/" + meta["reference"]
        self.assertEqual(self.get(url), base64.b64decode(PIXEL.split(",")[1]))
        self.assertEqual(json.loads(self.get("feed?details=1"))[0]["meta"], meta)
        for action, names in (("trash", [name, "../projets.json"]), ("delete", [name]), ("restore", [name]), ("autre", [name])):
            self.assertIn("error", self.post("fluxImages", names=names, action=action))
        self.assertEqual(len(json.loads(self.get("feed"))), 2)
        for one in (first, second):
            for action in ("trash", "delete"):
                self.assertEqual(self.post("fluxImages", names=[one["name"]], action=action), {})
            if one is first:
                self.assertTrue(self.get(url))
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.get(url)
        error.exception.close()
        self.assertFalse(json.loads(self.get("feed?trash=1")))

    def test_flux_collections(self):
        self.install_flux()
        self.load()
        name = self.draw()["name"]
        key = self.post("fluxCollection", action="create", title=" Mer ", names=[name])["key"]
        for title in ("mer", " ", "x" * 81):
            self.assertIn("error", self.post("fluxCollection", action="create", title=title))
        self.assertIn("error", self.post("fluxCollection", action="move", key="absent", names=[name]))
        invalid = [name, "../1.webp"]
        self.assertIn("error", self.post("fluxCollection", action="move", key="", names=invalid))
        self.assertIn("error", self.post("fluxImages", action="favorite", names=invalid))
        self.assertFalse(flux.favorites())
        config.FLUX_KEEP = 1
        old = self.draw()["name"]
        self.assertEqual(self.draw()["expired"], [old])
        self.assertEqual(self.post("fluxImages", action="trash", names=[name]), {})
        self.assertIn("error", self.post("fluxHero", project=self.project, name=name, title="Mer"))
        self.assertFalse(self.data()["assets"])
        self.assertEqual(self.post("fluxImages", action="restore", names=[name]), {})
        self.restart()
        self.assertEqual(json.loads(self.get("feed-collections")), {key: {"title": "Mer", "names": [name]}})
        other = self.post("fluxCollection", action="create", title="Port")["key"]
        groups = self.post("fluxCollection", action="move", key=other, names=[name])["groups"]
        self.assertEqual((groups[key]["names"], groups[other]["names"]), ([], [name]))
        for action in ("trash", "delete"):
            self.assertEqual(self.post("fluxImages", action=action, names=[name]), {})
        self.assertEqual(json.loads(self.get("feed-collections"))[other]["names"], [])

    def test_flux_exploration(self):
        self.install_flux()
        root = self.folder / "flux"
        image = Image.new("RGBA", (120, 100))
        image.paste("blue", (25, 20, 85, 80))
        image.save(root / "1.webp")
        before = self.get("feed/1.webp")
        clean = self.post("fluxAnalyse", name="1.webp")
        self.assertEqual(len(clean["criteria"]), 5)
        self.assertEqual(clean["score"], sum(c["points"] for c in clean["criteria"]))
        image.paste("red", (98, 22, 118, 55))
        image.save(root / "2.webp")
        self.assertLess(self.post("fluxAnalyse", name="2.webp")["score"], clean["score"])
        Image.new("RGB", (40, 40), "white").save(root / "5.webp")
        self.assertIn("indiscernable", self.post("fluxAnalyse", name="5.webp")["error"])
        Image.new("RGB", (4097, 8)).save(root / "6.webp")
        self.assertIn("trop grande", self.post("fluxUpscale", name="6.webp")["error"])
        (root / "3.webp").write_bytes(b"illisible")
        for order in ("fluxUpscale", "fluxAnalyse"):
            for name in ("../1.webp", "3.webp", "4.webp"):
                self.assertIn("error", self.post(order, name=name))
        with patch.object(config, "FLUX_KEEP", 1):
            copy = self.post("fluxUpscale", name="1.webp")
        self.assertEqual(copy["meta"]["parent"], "1.webp")
        self.assertEqual(self.get("feed/1.webp"), before)
        with Image.open(root / copy["name"]) as result:
            self.assertEqual(result.size, (240, 200))
            self.assertEqual(result.mode, "RGBA")
        self.load()
        ref = {"name": "1.webp", "url": "data:image/webp;base64," + base64.b64encode(before).decode()}
        child = self.draw(reference=ref, seed=13)
        self.assertEqual(child["meta"]["parent"], "1.webp")
        self.assertNotIn("parent", self.draw(reference=dict(ref, url=PIXEL))["meta"])
        self.post("fluxImages", names=["1.webp"], action="trash")
        self.assertIn("error", self.post("fluxUpscale", name="1.webp"))
        self.post("fluxImages", names=["1.webp"], action="delete")
        replay = self.draw(reference=ref, seed=13, replay=child["name"])
        self.assertEqual(replay["meta"]["parent"], "1.webp")

    def test_page_flux_exploration(self):
        self.install_flux()
        image = Image.new("RGB", (128, 128), "white")
        image.paste("blue", (20, 24, 108, 104))
        image.save(self.folder / "flux/1.webp")
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.click(".openFlux")
        page.click(".analyseFlux")
        expect(page.locator(".scoreFlux")).to_contain_text("Lisibilité 3D")
        page.click(".upscaleFlux")
        expect(page.locator(".fluxMeta")).to_contain_text("256 × 256")
        expect(page.locator(".treeFlux button")).to_have_count(2)
        for width in (360, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 850})
            for selector in (".fluxDialog .dbody", ".fluxMeta", ".treeFlux"):
                self.assertTrue(page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth"), (width, selector))
        page.locator(".treeFlux button").first.click()
        expect(page.locator(".fluxMeta")).to_contain_text("Image sans fiche")
        page.reload()
        page.locator(".openFlux").last.click()
        page.click(".exploreFlux summary")
        expect(page.locator(".treeFlux button")).to_have_count(2)
        self.post("fluxImages", names=["1.webp"], action="trash")
        self.post("fluxImages", names=["1.webp"], action="delete")
        page.reload()
        page.click(".openFlux")
        page.click(".exploreFlux summary")
        expect(page.locator(".treeFlux")).to_contain_text("Parent absent")
        self.assertFalse(self.errors)

    def test_flux_ancienne_image(self):
        self.install_flux()
        root = self.folder / "flux"
        Image.new("RGB", (20, 20), "blue").save(root / "1.webp")
        (root / "2.webp").write_bytes(b"illisible")
        request = {"project": self.project, "name": "1.webp", "title": "Mer"}
        for changes in ({"name": "2.webp"}, {"name": "../1.webp"}, {"project": "absent"}, {"title": " "}):
            self.assertIn("error", self.post("fluxHero", **(request | changes)))
        self.assertFalse(self.data()["assets"])
        self.assertIn("asset", self.post("fluxHero", **request))
        self.assertEqual(self.data()["asset"]["steps"][0]["status"], "ready")
        self.assertTrue((root / "1.webp").is_file())

    def test_page_flux_pipeline(self):
        self.install_flux()
        self.load()
        first = self.draw("Phare bleu")["name"]
        self.draw("Port")
        self.post("fluxUnload")
        page = self.visit()
        page.click('nav a[href="#flux"]')
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click(".chooseFlux")
        page.click(".allFlux")
        expect(page.locator(".objectFlux")).to_be_hidden()
        page.click(".batchFav")
        expect(page.locator(".onlyFav span")).to_have_text("2")
        page.click(".chooseFlux")
        page.click(".allFlux")
        page.click(".fileFlux")
        page.fill(".fluxForm input", "Bord de mer")
        page.click(".fluxForm .primary")
        expect(page.locator(".groupFlux")).to_contain_text("Bord de mer")
        page.reload()
        page.click(".foldersFlux")
        page.click(".folderList button:last-child")
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click(".foldersFlux")
        page.click(".renameFolder")
        page.fill(".fluxForm input", "Côte")
        page.click(".fluxForm .primary")
        expect(page.locator(".groupFlux")).to_contain_text("Côte")
        page.click(".foldersFlux")
        page.click(".removeFolder")
        page.click(".fluxForm .primary")
        expect(page.locator(".groupFlux")).to_be_hidden()
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click('[data-index="0"] .openFlux')
        for width in (360, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            self.assertTrue(page.evaluate("$('.previewActions').scrollWidth <= $('.previewActions').clientWidth"), width)
        page.set_viewport_size({"width": 360, "height": 800})
        page.click(".toPipeline")
        expect(page.locator(".fluxForm input")).to_have_value("Phare bleu")
        page.fill(".fluxForm input", "Tour")
        page.click(".fluxForm .primary")
        page.wait_for_url("**/#pipeline")
        [asset] = projects.assets_in(projects.roots()[self.project])
        shown = self.shown(asset)
        self.assertEqual((shown["name"], shown["description"], shown["steps"][0]["summary"]), ("Tour", "Phare bleu", "Image importée"))
        self.assertFalse(server.queue.jobs)
        self.assertFalse((asset / "hero_cut.png").exists())
        with Image.open(flux.find(first)) as original, Image.open(asset / "hero.png") as hero:
            self.assertEqual(original.convert("RGB").tobytes(), hero.tobytes())
        self.post("fluxImages", names=[first], action="trash")
        self.assertTrue((asset / "hero.png").is_file())
        page.click("[data-a=start-0]")
        self.wait(lambda: self.question(asset) == "drive")
        self.assertTrue((asset / "hero_cut.png").exists())
        self.assertFalse(self.errors)

    def test_page_flux_bibliotheque(self):
        """Une série, ses paramètres, les téléchargements et le tri dans Chrome."""
        self.install_flux()
        self.load()
        first = self.draw("Un phare <rouge>")
        second = self.draw("Un phare <rouge>")
        other = self.draw("Un moulin", reference={"name": "a.png", "url": PIXEL})
        self.post("fluxFavorite", name=first["name"], favorite=True)
        self.post("fluxUnload")
        page = self.visit()
        page.click('nav a[href="#flux"]')
        expect(page.locator(".tileFlux")).to_have_count(3)
        page.click(".historyFlux")
        expect(page.locator(".fluxGroups article")).to_have_count(2)
        page.fill(".fluxHistory input", "phare")
        page.click(".viewGroup")
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click(".chooseFlux")
        page.click(".allFlux")
        expect(page.locator(".picked")).to_have_count(2)
        for width in (360, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 850})
            self.assertTrue(page.evaluate("$('.feed').scrollWidth <= $('.feed').clientWidth"), width)
            self.assertTrue(page.evaluate("$('.tileFlux').clientHeight > 100"), width)
        with page.expect_download() as downloaded:
            page.click(".zipFlux")
        with ZipFile(downloaded.value.path()) as archive:
            self.assertEqual(set(archive.namelist()), {first["name"], second["name"], "parametres.json"})
            self.assertEqual(json.loads(archive.read("parametres.json"))[first["name"]], first["meta"])
        page.click(".moveFlux")
        expect(page.locator(".tileFlux")).to_have_count(0)
        page.reload()
        expect(page.locator(".tileFlux")).to_have_count(1)
        page.click(".binFlux")
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click(".chooseFlux")
        page.click(".allFlux")
        page.click(".moveFlux")
        expect(page.locator(".tileFlux")).to_have_count(0)
        page.click(".binFlux")
        expect(page.locator(".onlyFav span")).to_have_text("1")
        page.click('[data-index="2"] .openFlux')
        expect(page.locator(".fluxMeta")).to_contain_text(str(other["meta"]["parameters"]["seed"]))
        with page.expect_download() as one:
            page.click(".previewActions a")
        self.assertEqual(one.value.path().read_bytes(), self.get("feed/" + other["name"]))
        page.click(".fluxMeta .reuseFlux")
        expect(page.locator(".feed textarea")).to_have_value("Un moulin")
        expect(page.locator(".refFile img")).to_be_visible()
        page.select_option(".fluxModel select", "SD-Turbo")
        page.fill(".feed textarea", "Un grand moulin")
        page.fill(".variety input", "25")
        page.click(".large")
        page.click(".fold")
        page.reload()
        expect(page.locator(".tiles.expandedTiles")).to_be_visible()
        expect(page.locator(".feedSettings")).to_be_hidden()
        page.click(".fold")
        expect(page.locator(".refFile img")).to_be_visible()
        expect(page.locator(".feed textarea")).to_have_value("Un grand moulin")
        expect(page.locator(".fluxModel select")).to_have_value("SD-Turbo")
        expect(page.locator(".variety input")).to_have_value("25")
        expect(page.locator("[aria-label=Style]")).to_have_value("Argile")
        self.assertFalse(flux._running)
        page.click(".historyFlux")
        page.fill(".fluxHistory input", "phare")
        page.click(".historyActions .reuseFlux")
        expect(page.locator(".feed textarea")).to_have_value("Un phare <rouge>")
        expect(page.locator(".refFile img")).to_have_count(0)
        page.click('[data-index="0"] .openFlux')
        page.click(".previewMove")
        expect(page.locator(".tileFlux")).to_have_count(2)
        page.click(".binFlux")
        page.click(".chooseFlux")
        page.click(".openFlux")
        page.click(".eraseFlux")
        page.keyboard.press("Escape")
        expect(page.locator(".tileFlux")).to_have_count(1)
        page.click(".eraseFlux")
        page.click(".confirmErase")
        expect(page.locator(".tileFlux")).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_page_flux(self):
        """L'écran Flux avec le vrai serveur, et une page que le navigateur revérifie à chaque visite."""
        self.install_flux()
        for file in ("", "app.js", "flux.css"):
            with urllib.request.urlopen(self.url + file) as response:
                self.assertEqual(response.headers["Cache-Control"], "no-cache", file)
        page = self.visit()
        page.click('nav a[href="#flux"]')
        page.click(".example")
        self.assertIn("Petit robot", page.input_value(".feed textarea"))
        expect(page.locator(".toggleRun")).to_be_disabled()
        page.fill(".feed textarea", "un phare")
        with patch.object(flux.gemini, "ask", lambda *_: {"prompt": "un grand phare rouge"}):  # jamais le vrai agy
            page.click(".improve")
            expect(page.locator(".feed textarea")).to_have_value("un grand phare rouge")
        page.keyboard.press("Control+z")
        expect(page.locator(".feed textarea")).to_have_value("un phare")
        with patch.object(flux.gemini, "ask", side_effect=RuntimeError("Gemini est déconnecté")):
            page.click(".improve")
            expect(page.locator("#toast")).to_contain_text("Gemini est déconnecté")
        self.assertEqual(page.input_value(".feed textarea"), "un phare")
        expect(page.locator(".toggleRun")).to_be_disabled()
        page.click(".loadModel")
        expect(page.locator(".loadModel")).to_have_text("Décharger")
        page.click(".toggleRun")
        expect(page.locator(".tileFlux")).to_have_count(4)
        expect(page.locator(".feedStatus")).to_contain_text("Série terminée")
        page.click('[data-index="0"] .heart')
        self.wait(lambda: flux.favorites())
        self.draw("un deuxième phare")
        page.reload()
        expect(page.locator(".heart[aria-pressed=true]")).to_have_count(1)
        page.click(".onlyFav")
        expect(page.locator(".tileFlux")).to_have_count(1)
        page.click(".onlyFav")
        self.assertEqual(page.get_attribute(".heart", "aria-pressed"), "true")
        self.assertTrue(page.evaluate("fetch($('.openFlux img').src).then(r => r.ok)"))
        page.wait_for_selector('[data-index="1"]')
        page.click('[data-index="0"] .openFlux')
        page.keyboard.press("ArrowRight")
        expect(page.locator(".previewActions span")).to_contain_text("2 /")
        page.click(".useFlux")
        expect(page.locator(".refFile img")).to_be_visible()
        page.fill(".feed textarea", "Variante")
        page.click(".toggleRun")
        self.wait(lambda: any(Image.open(path).convert("RGB").getpixel((4, 4))[2] > 200 for path in (self.folder / "flux").glob("*.webp")))
        expect(page.locator(".feedStatus")).to_contain_text("Série terminée")
        page.select_option(".fluxModel select", "SD-Turbo")  # décharge, sans rien charger
        expect(page.locator(".loadModel")).to_have_text("Charger")
        expect(page.locator(".fluxModel select")).to_have_value("SD-Turbo")
        self.assertEqual(flux._running, {})
        self.memory = 100
        page.click(".loadModel")
        expect(page.locator(".feedStatus")).to_contain_text("Go libres")
        self.assertEqual(self.errors, [])

    def test_reglages(self):
        """Ceux de la machine ; ceux des objets sont dans test_projets."""
        self.assertEqual(self.post("machine", changes={"port": 9333, "retry": 20}), {})
        saved = load_json(config.SETTINGS_FILE)
        self.assertEqual((saved["CHROME_PORT"], saved["GPU_RETRY_S"]), (9333, 20))
        for wrong in ({"port": 0}, {"blender": "absent"}, {"profile": "relatif"}, {"retry": 5, "wait": "x"}, {"count": 3}):
            self.assertIn("error", self.post("machine", changes=wrong), wrong)
        self.assertEqual(load_json(config.SETTINGS_FILE), saved)
        self.assertEqual(self.data()["machine"]["port"], 9333)

    def test_terminal_ferme(self):
        """Fermer le terminal, ou tuer le serveur, arrête la pipeline : elle ne continue pas seule à occuper le GPU."""
        for how in (signal.SIGHUP, signal.SIGKILL):
            with self.subTest(how):
                root = Path(tempfile.mkdtemp(dir=self.folder))
                projects.make(root / "projet", "Lent")
                [asset] = projects.create_assets(root / "projet", [{"name": "objet"}], {})
                (asset / "hero_cut.png").touch()
                known = root / "projets.json"
                (root / "pipeline_lente.py").write_text(SLOW.format(root=str(config.CODE)))
                (root / "serveur.py").write_text(SERVER.format(root=str(config.CODE), slow=str(root / "pipeline_lente.py"), asset=str(asset), known=str(known)))
                master, slave = pty.openpty()
                process = subprocess.Popen([sys.executable, str(root / "serveur.py")], stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
                os.close(slave)
                self.wait((asset / "debut").exists)
                self.assertTrue((root / "verifie").exists())  # le GPU perdu a été rendu avant d'en demander un autre
                time.sleep(0.5)  # le temps que `serve` pose ses signaux
                os.close(master)
                process.send_signal(how)
                process.wait(15)
                self.wait((asset / "rendu").exists)
                self.assertEqual(load_json(known)["queue"], [asset.name])  # repris au prochain lancement, quand l'utilisateur le demandera

    def test_refus(self):
        """Une autre page web ne peut ni lire ni commander, et aucun fichier hors des images prévues n'est servi."""
        [asset] = self.create("coffre")
        (asset / "refs").mkdir()
        self.assertEqual(self.post("machine", {"Host": "pirate.example"}, changes={}), {"code": 403})
        self.assertEqual(self.post("machine", {"Content-Type": "text/plain"}, changes={}), {"code": 400})
        self.assertFalse(config.SETTINGS_FILE.exists())
        self.assertIn("n'existe pas", self.post("stop", asset="../..")["error"])
        self.assertIn("error", self.post("inconnu", asset=asset.name))
        for path in (f"files/{asset.name}/..%2Fobjet.json", f"files/{asset.name}/ref-..%2Fobjet.json", "files/../x", f"model/{asset.name}", f"model/{asset.name}/raw", f"model/{asset.name}/1", f"model/{asset.name}/..%2Fobjet.json", "../config.py", "%2e%2e/config.py", "files/absent/p1"):
            with self.assertRaises(urllib.error.HTTPError) as refused:
                self.get(path)
            self.assertEqual(refused.exception.code, 404, path)
            refused.exception.close()
        for path, file in (("", "rebuild/model.glb"), ("/raw", "trellis/trellis2_1024/raw.glb"), ("/2", "rebuild/passes/002/model.glb")):
            (asset / file).parent.mkdir(parents=True, exist_ok=True)
            (asset / file).write_text(file)
            self.assertEqual(self.get(f"model/{asset.name}{path}").decode(), file)

    def visit(self):
        """La vraie page, dans un vrai Chrome. Ses erreurs vont dans `self.errors`."""
        if not hasattr(self, "errors"):
            self.errors = []
        page = chrome().new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        self.addCleanup(page.close)
        page.set_default_timeout(15_000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.add_init_script("""const later = setTimeout
            window.setTimeout = (run, delay, ...rest) => later(run, delay === 1000 ? 200 : delay, ...rest)  // la page relit le serveur plus souvent
            window.told = []
            window.Notification = class { constructor(title, { body }) { told.push([title, body]) } static requestPermission() { return Promise.resolve('granted') } }""")
        page.goto(self.url)
        return page

    def answer(self, page, *clicks):
        """Ouvre la question de la carte en cours, puis clique dans la fenêtre."""
        page.click(".live [data-a=answer]")
        for action in clicks:
            page.click(f"dialog [data-a={action}]")

    def test_page_preparer(self):
        """Créer, décrire et régler sans rien perdre : ni en changeant d'objet, ni en fermant la page, ni quand le serveur ne répond plus."""
        reference = self.folder / "ref.png"
        Image.new("RGB", (8, 8), "blue").save(reference)
        root = projects.roots()[self.project]
        (root / "objets").rename(root / "ailleurs")  # aucun projet utilisable au premier lancement
        page = self.visit()
        for screen in ("atelier", "pipeline"):
            page.evaluate("name => location.hash = name", screen)
            expect(page.locator("main")).to_contain_text("Ton premier projet")
        (root / "ailleurs").rename(root / "objets")
        expect(page.locator("main")).to_contain_text("Ton premier objet")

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
        page.click(f"[data-a=select-{epee.name}]")
        expect(page.locator("h1")).to_have_text("Épée")
        self.assertEqual(page.input_value("[name=description]"), "")
        page.fill("[name=description]", "Une épée")
        page.click(f"[data-a=select-{coffre.name}]")
        expect(page.locator("h1")).to_have_text("Coffre")
        # Une saisie non validée survit aux lectures du serveur ; un nouvel objet s'affiche même au milieu d'un geste.
        page.fill("[name=count]", "7")
        projects.update(epee, version=2)
        page.wait_for_timeout(500)  # au moins une lecture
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
        self.assertFalse(server.queue.jobs)

        # Fermer, rouvrir : tout est retrouvé.
        page.close()
        page = self.visit()
        expect(page.locator("h1")).to_have_text("Coffre")
        self.assertEqual(page.input_value("[name=description]"), "Un coffre <b>en chêne</b>")
        expect(page.locator(".refEditor img")).to_have_count(2)
        self.assertTrue(page.evaluate("[...document.images].every(i => i.naturalWidth)"))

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
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        expect(page.locator("#saveStatus")).to_have_text("Enregistré")
        self.assertEqual(card(projects.assets_in(copy)[1])["description"], "Une épée courte")
        self.assertEqual(self.errors, [])

    def test_page_executer(self):
        """Un objet, de Démarrer au modèle livré, arrêté puis repris en plein calcul. Changer ensuite de héros archive la suite."""
        [coffre] = self.create("Coffre")
        self.order("settings", coffre, changes={"count": 5})
        self.order("auto", coffre, step=1, enabled=False)
        page = self.visit()

        def pill(text):
            expect(page.locator(".stage.live .pill")).to_have_text(text)
        page.click("[data-a=start-0]")
        pill("À valider")
        self.assertTrue(page.title().startswith("À toi"))
        self.assertEqual(page.locator(".live [data-a=stop]").count(), 0)  # rien ne tourne : la question attend sur le disque
        self.answer(page)
        expect(page.locator("dialog")).to_contain_text("Idée <b>4</b>")  # affiché tel quel
        page.click("dialog [data-a=pick-1]")
        page.click("dialog [data-a=pick-4]")
        expect(page.locator("dialog [data-a=keep]")).to_contain_text("Créer 2 variantes")
        page.click("dialog [data-a=pick-1]")
        page.click("dialog [data-a=keep]")
        pill("Prête")
        self.assertEqual(page.evaluate("liveStep()"), 1)

        page.click("[data-a=start-1]")
        pill("À valider")
        self.assertEqual(page.locator(".live [data-a=stop]").count(), 1)  # celle-ci retient un GPU
        self.answer(page)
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
        self.answer(page, "reply-drive")
        expect(page.locator("#step2.live .pill")).to_have_text("À valider")
        self.assertIn("/hero?", page.evaluate("pic('hero')"))  # le héros détouré, pas la proposition
        self.answer(page, "face-left", "front")
        expect(page.locator(".live .notice")).to_contain_text("Garde celles")
        self.answer(page, "redo-top", "views")
        page.wait_for_function("data.asset.views.find(v => v.id === 'top').attempts.length === 2")
        self.answer(page, "views")
        expect(page.locator(".progress")).to_contain_text("4 / 4")
        self.assertEqual(load_json(coffre / "views/cameras.json")["turn"], -90)

        # Les réglages d'une étape finie sont ceux qui ont servi, et un autre héros archive la suite.
        page.click("[data-a=expand-3] >> nth=0") if not page.is_visible("#step3 .detail") else None
        page.click("[data-a=settings-3]")
        expect(page.locator("#step3 .settingsGrid")).to_contain_text("GPT-6.3 Astra")
        page.click("#step3 .limits summary")
        expect(page.locator(".quotas")).to_contain_text("59 %")
        self.used = 60
        page.evaluate("{ const now = Date.now; Date.now = () => now() + 15_000 }")  # relues après 15 s
        expect(page.locator(".quotas")).to_contain_text("60 %")
        self.assertTrue(page.evaluate("$('.limits').open"))  # redessiner ne la referme pas
        page.click("[data-a=gallery] >> nth=0")
        page.click("dialog [data-a=pick-2]")
        page.click("dialog [data-a=replaceAsk]")
        self.assertIn("Reconstruction", page.inner_text(".affected"))
        page.click("dialog [data-a=replace]")
        pill("Prête")
        self.assertEqual(page.evaluate("[data.asset.run.hero, data.asset.passes.length]"), [2, 0])
        self.assertTrue((coffre / "archives/reprise_01/rebuild/model.glb").is_file())
        self.assertEqual(self.errors, [])

    def test_page_charge(self):
        """Cent objets et un serveur lent : la recherche garde la saisie, et une description tapée vite n'attend pas une lecture par touche."""
        *_, last = self.create(*(f"Automate {n:03d}" for n in range(100)))
        reading = server.snapshot

        def slowly(*args):
            time.sleep(0.2)
            return reading(*args)
        with patch.object(server, "snapshot", slowly):
            page = self.visit()
            page.locator("#search").press_sequentially("automate 099", delay=60)
            self.assertEqual((page.input_value("#search"), page.locator(".objectRow").count()), ("automate 099", 1))
            page.click(f"[data-a=select-{last.name}]")
            expect(page.locator("h1")).to_have_text("Automate 099")
            text = "un automate en laiton avec trois pistons"
            page.locator("[name=description]").fill("")
            page.locator("[name=description]").press_sequentially(text, delay=20)
            started = time.monotonic()
            self.wait(lambda: card(last)["description"] == text)
            self.assertLess(time.monotonic() - started, 4)  # une lecture par touche en demanderait 8
        self.assertEqual(self.errors, [])

    def test_page_suivi(self):
        """Un objet attend son héros, un autre calcule, deux sont en file : notifications, ordre, puis redémarrage du serveur."""
        coffre, epee = self.create("Coffre", "Épée")
        canon, bouclier = self.ready("Canon", "Bouclier")
        self.order("start", coffre, step=0)
        self.wait(lambda: self.question(coffre) == "hero")
        page = self.visit()
        page.click("[data-a=services]")
        page.click("dialog [data-a=notifications]")
        expect(page.locator("dialog [data-a=notifications]")).to_have_attribute("aria-checked", "true")
        page.click("dialog [data-a=close] >> nth=0")
        page.evaluate("document.hasFocus = () => false")
        page.click(f"[data-a=select-{epee.name}]")
        page.click("[data-a=start-0]")
        page.wait_for_function("told.length")
        self.assertEqual(page.evaluate("told"), [["À valider · Épée", "Choisis le héros"]])  # rien sur Coffre, qui attendait déjà
        page.evaluate("delete document.hasFocus")
        self.answer(page, "pick-1", "keep")
        expect(page.locator("#step1.live .pill")).to_have_text("À valider")
        self.answer(page, "reply-drive")
        expect(page.locator("#step1.live .pill")).to_have_text("En cours")

        page.click("[data-a=selection]")
        for asset in (canon, bouclier, coffre):
            page.click(f"[data-a=mark-{asset.name}]")
        page.click("[data-a=batch]")
        expect(page.locator("dialog")).to_contain_text("2 prêts")
        page.click("dialog [data-a=enqueue]")
        expect(page.locator(".workGroup.queued .work")).to_have_count(2)
        expect(page.locator(".workGroup.queued")).to_contain_text("Colab occupé par « Épée »")
        page.click(f"[data-a=up-{bouclier.name}]")
        expect(page.locator(".workGroup.queued .work").first).to_contain_text("Bouclier")
        page.click(f"[data-a=removeQueue-{bouclier.name}]")
        expect(page.locator(".workGroup.queued .work")).to_have_count(1)
        sections = "[...document.querySelectorAll('.workGroup')].map(g => [g.className.split(' ')[1], g.querySelector('.job').title])"
        self.assertEqual(page.evaluate(sections), [["waiting", "Coffre"], ["running", "Épée"], ["queued", "Canon"]])

        # Le serveur redémarre : tout est retrouvé, et rien ne part avant « Reprendre la file ».
        self.restart()
        expect(page.locator(".workGroup.queued")).to_contain_text("File en pause")
        self.assertEqual(page.evaluate(sections), [["waiting", "Coffre"], ["queued", "Épée"]])
        self.assertEqual(self.data()["queue"], [epee.name, canon.name])
        page.click("[data-a=continue]")
        page.click(f"[data-a=decide-{epee.name}]")
        page.click("dialog [data-a=reply-drive]")
        page.click(f"[data-a=haltAsk-{epee.name}]")
        page.click("dialog [data-a=halt]")
        page.click(f"[data-a=decide-{canon.name}]")  # le suivant est parti seul
        self.assertEqual(self.state(epee)[0], "stopped")

        # Un GPU peut-être resté loué se voit sur les deux écrans, jusqu'à ce que l'utilisateur dise l'avoir vérifié.
        self.google = False
        (canon / "google_muet").touch()
        page.evaluate("document.activeElement.blur(); $('#dialog').close()")
        self.order("stop", canon)
        for screen in ("suivi", "pipeline"):
            page.evaluate("name => location.hash = name", screen)
            expect(page.locator("main [role=alert]").first).to_contain_text("tourne peut-être encore")
            self.assertEqual(page.get_attribute("[role=alert] a", "href"), "https://colab.research.google.com/")
        page.click("main [role=alert] [data-a=continue]")
        page.wait_for_function("!data.held")
        self.assertFalse(config.GPU_FILE.exists())
        self.assertEqual(self.errors, [])

    def test_page_variantes(self):
        """Trois variantes de deux séries. Une seule est lancée, et ses vues conformes passent seules."""
        [coffre] = self.create("Coffre")
        page = self.visit()

        def state(name, status):
            page.wait_for_function("([name, status]) => data.assets.some(a => a.name === name && runStatus(a) === status)", arg=[name, status])
        page.click("[data-a=start-0]")
        state("Coffre", "waiting")
        self.answer(page, "series")
        page.fill("dialog [name=description]", "a red chest, white background")
        page.click("dialog [data-a=choose-mode-1]")
        page.click("dialog .primary")
        page.wait_for_function("data.asset.heroes.length === 6")
        state("Coffre", "waiting")
        self.answer(page)
        expect(page.locator("dialog")).to_contain_text("Série 02 · Prompt direct")
        for number in (1, 5, 6):
            page.click(f"dialog [data-a=pick-{number}]")
        page.click("dialog [data-a=keep]")
        for n, name in enumerate(("Bois", "Fer", "Or")):
            page.locator("dialog [name=title]").nth(n).fill(name)
        page.click("dialog .primary")
        expect(page.locator("main")).to_contain_text("Groupe de variantes")
        _, bois, *_ = projects.assets_in(coffre.parent.parent)
        self.assertEqual(server.queue.jobs.keys(), {coffre.name})

        (bois / "vite").touch()
        page.evaluate("slug => selectObject(slug)", bois.name)
        expect(page.locator("h1")).to_have_text("Bois")
        page.click("[data-a=expand-2] >> nth=0")
        page.click("[data-a=settings-2]")
        page.click("[data-a=validate]")
        expect(page.locator("[data-a=validate]")).to_have_attribute("aria-checked", "true")
        page.click("[data-a=start-0]")
        expect(page.locator("#step1.live .pill")).to_have_text("À valider")
        self.answer(page, "reply-drive")
        expect(page.locator("#step2.live .pill")).to_have_text("À valider")
        self.answer(page, "front")
        state("Bois", "done")
        self.assertEqual(page.evaluate("data.assets.find(a => a.name === 'Or').steps[0].status"), "ready")
        self.assertEqual(self.errors, [])

    def model(self):
        """Un vrai GLB, assez petit pour s'afficher vite : une pyramide."""
        path = self.folder / "pyramide.glb"
        trellis_local._write(path, np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float), np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]))
        return path.read_bytes()

    def test_page_comparer(self):
        """Comparer deux agents, repartir d'une passe, puis restaurer la reprise."""
        model = self.model()
        coffre = self.finished()
        page = self.visit()
        page.evaluate("location.hash = 'atelier'")
        page.click(".report [data-a=copyPass]")
        expect(page.locator("h1")).to_have_text("Coffre · copie")
        copy = projects.assets_in(coffre.parent.parent)[1]
        self.order("settings", copy, changes={"agent": "Claude", "agentModel": "claude-opus-5-6"})
        page.click("[data-a=start-3]")
        expect(page.locator(".progress")).to_contain_text("4 / 4")

        page.evaluate("location.hash = 'atelier'")
        page.click("[data-a=compare]")
        expect(page.locator("#toast")).to_contain_text("GLB est indisponible")  # ceux des tests sont faux : les rendus restent
        self.assertEqual(page.locator(".pair .model img").count(), 2)
        page.click("#object1")
        page.locator("#options button", has_not_text="copie").click()
        expect(page.locator(".pair section").nth(1)).to_contain_text("ChatGPT · GPT-6.3 Astra")
        expect(page.locator(".pair section").first).to_contain_text("Claude · Opus 5.6")
        self.assertNotIn("Références différentes", page.inner_text("dialog"))
        for asset in (coffre, copy):
            (asset / "rebuild/passes/001/model.glb").write_bytes(model)
        page.click("[data-a=models]")
        page.wait_for_function("viewers.length === 2")
        page.focus(".pair canvas")
        page.keyboard.press("ArrowLeft")
        self.assertTrue(page.evaluate("JSON.stringify(viewers[0].pose().position.map(Math.fround)) === JSON.stringify(viewers[1].pose().position.map(Math.fround))"))
        page.click("[data-a=linked]")
        page.focus(".pair canvas")
        page.keyboard.press("ArrowLeft")
        self.assertFalse(page.evaluate("JSON.stringify(viewers[0].pose().position.map(Math.fround)) === JSON.stringify(viewers[1].pose().position.map(Math.fround))"))
        page.click("[data-a=sideMenu-1]")
        expect(page.locator("#dialogTitle")).to_contain_text("B · Coffre · Passe 01")
        page.click("[data-a=sideRestart-1]")
        page.fill("dialog [name=message]", "Affine")
        page.click("dialog .primary")
        self.wait(lambda: self.state(coffre)[0] == "done" and self.idle())

        page.click(".studio [data-a=history]")
        page.click("dialog [data-a^=archive-]")
        expect(page.locator(".affected")).to_contain_text("Rien ne démarre")
        page.click("dialog .primary")
        expect(page.locator("dialog")).to_be_hidden()
        self.assertEqual((coffre / "rebuild/passes/001/model.glb").read_bytes(), model)
        self.assertEqual(self.state(coffre)[0], "done")
        self.assertEqual(self.errors, [])

    def test_page_gestion(self):
        """Retirer une variante, faire de la place, puis déplacer le projet, sans toucher aux autres objets."""
        coffre = self.finished()
        copy = projects.find(self.order("duplicate", coffre, **{"pass": 1})["asset"])
        (coffre / "archives/reprise_01/rebuild").mkdir(parents=True)
        (coffre / "archives/reprise_01/rebuild/model.glb").write_bytes(b"0" * 1000)
        page = self.visit()
        page.click(f"[data-a=manage-{copy.name}]")
        page.click("dialog [data-a=discard]")
        page.click("dialog [data-a=remove]")
        expect(page.locator(".objectRow")).to_have_count(1)
        page.click("[data-a=trash]")
        page.click(f"[data-a=restore-{copy.name}]")
        expect(page.locator("h1")).to_have_text("Coffre · copie")
        page.click(f"[data-a=manage-{copy.name}] >> nth=0")
        page.click("dialog [data-a=discard]")
        page.click("dialog [data-a=remove]")
        page.click("[data-a=trash]")
        page.click("dialog [data-a=storage]")
        page.click("[data-a=emptyAsk]")
        page.click("[data-a=emptyTrash]")
        page.click(f"[data-a=purgeAsk-{coffre.name}]")
        page.click(f"dialog [data-a=purge-{coffre.name}]")
        expect(page.locator("dialog")).to_contain_text("Rien à récupérer")
        self.assertFalse((coffre / "archives").exists() or copy.exists())
        with patch("storage.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "pas de réseau")):
            page.click("dialog [data-a=drive]")
            expect(page.locator("dialog")).to_contain_text("Drive ne répond pas")
        with patch("storage.subprocess.run", return_value=subprocess.CompletedProcess([], 3, "", "")):
            page.click("dialog [data-a=drive]")
            expect(page.locator("dialog")).to_contain_text("rien laissé sur ton Drive")
        page.click("dialog [data-a=close] >> nth=0")

        root, target = projects.roots()[self.project], self.folder / "disque" / "Forge"
        page.click("[data-a=projects]")
        page.click("dialog [data-a=paths]")
        page.fill("dialog [name=output]", str(self.folder / "Modèles"))
        page.click("dialog .primary")
        page.click("#step3 [data-a=export]")
        expect(page.locator("#toast")).to_contain_text("GLB copié")
        expect(page.locator("#step3 [data-a=export]")).to_have_count(0)
        page.click("[data-a=projects]")
        page.click("dialog [data-a=paths]")
        page.click("dialog [data-a=relocate]")
        page.click("dialog .primary")
        expect(page.locator("#toast")).to_contain_text("existe déjà")
        expect(page.locator("#copying")).to_be_hidden()
        page.fill("dialog [name=path]", str(target))
        page.click("dialog .primary")
        expect(page.locator("dialog")).to_contain_text("Projet déplacé")
        self.assertTrue(root.exists())
        page.click("dialog [data-a=removeOld]")
        expect(page.locator("dialog")).to_be_hidden()
        self.assertFalse(root.exists())
        expect(page.locator("h1")).to_have_text("Coffre")
        self.assertEqual((self.errors, projects.find(coffre.name).parent.parent), ([], target))

    def test_page_imports(self):
        """Un GLB, puis un héros déjà détouré : vérifiés, montrés, et rien ne démarre."""
        (self.folder / "brut.glb").write_bytes(self.model())
        image = Image.new("RGBA", (64, 64))
        image.paste("blue", (16, 16, 48, 48))
        image.save(self.folder / "détouré.png")
        [asset] = self.create("Or")
        self.order("auto", asset, step=1, enabled=False)
        self.order("start", asset, step=0)
        self.wait(lambda: self.question(asset) == "hero")
        self.order("hero", asset, number=1)
        self.wait(lambda: self.state(asset)[0] == "ready" and self.idle())
        page = self.visit()

        def choose(step, action, file):
            page.click(f"[data-a=stepMenu-{step}]")
            page.click(f"dialog [data-a={action}]")
            page.set_input_files("#importFile", self.folder / file)
        (self.folder / "faux.png").write_bytes(b"non")
        (self.folder / "faux.glb").write_bytes(b"glTF mais pas un modele")
        for step, action, file in ((0, "importHero", "faux.png"), (1, "importRaw", "faux.glb")):
            choose(step, action, file)
            expect(page.locator("#importNote")).to_contain_text("n’est pas")
            self.assertTrue(page.is_disabled("dialog .primary"))
            page.click("[data-a=close] >> nth=0")
        choose(1, "importRaw", "brut.glb")
        page.wait_for_selector("#importPreview canvas")
        expect(page.locator("dialog")).to_contain_text("Rien ne démarre")
        page.click("dialog .primary")
        expect(page.locator("#step2.live .pill")).to_have_text("Prête")
        choose(0, "importHero", "détouré.png")
        expect(page.locator("#importNote")).to_contain_text("Déjà détourée")
        page.click("dialog .primary")
        page.wait_for_function("data.asset.heroes.some(h => h.name === 'détouré')")
        self.assertEqual(page.evaluate("data.asset.steps.map(s => s.status)"), ["done", "ready", "blocked", "blocked"])  # l'ancien brut dépendait de l'ancien héros
        choose(1, "importRaw", "brut.glb")
        page.click("dialog .primary:enabled")
        expect(page.locator("#step2.live .pill")).to_have_text("Prête")
        page.click("[data-a=expand-1] >> nth=0")
        page.click("#step1 [data-a=rawModel]")
        page.wait_for_selector("dialog .model canvas")
        self.assertTrue(self.idle())
        self.assertEqual(self.errors, [])
