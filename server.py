"""Le serveur de l'interface, sur cette machine seulement : il montre l'état des objets et pilote la pipeline."""

import errno
import io
import json
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from contextlib import suppress
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from multiprocessing import Pipe
from pathlib import Path
from shutil import copyfileobj
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image

import check
import config
import pipeline
import settings
from services import limits
from snapshot import assets, media, snapshot
from state import hero_ready
from steps import pick, rebuild

PIPELINE = [sys.executable, "-m", "pipeline"]
STOP_MAX_WAIT_S = 180  # rendre le GPU prend une dizaine de secondes
MAX_BODY = 500_000_000  # les images de référence


class Job:
    """Le travail en cours, ou le dernier. Un seul à la fois : deux partageraient la session Colab et l'onglet Flow."""

    def __init__(self):
        self.running = self.stopped = False
        self.assets, self.working = [], []  # tous les objets du lancement, et ceux de l'étape en cours
        self.step, self.task, self.question = None, 0, None
        self.started = self.ended = None
        self.run, self.failed = 0, set()  # numéro du lancement, et ses objets en échec pendant que les autres continuent
        self.events = deque(maxlen=500)  # du plus récent au plus ancien

    def start(self, assets: list[Path]) -> None:
        ours, theirs = Pipe()
        # Sa propre session : « Arrêter » atteint aussi les programmes qu'il a lancés, et le CLI Colab n'y trouve pas de terminal.
        self.process = subprocess.Popen(
            [*PIPELINE, str(theirs.fileno()), *map(str, assets)],
            cwd=config.ROOT, stdin=subprocess.DEVNULL, pass_fds=[theirs.fileno()], start_new_session=True,
        )
        theirs.close()
        self.channel, self.assets, self.working = ours, assets, []
        self.step, self.task, self.question = None, 0, None
        self.started, self.ended = time.time(), None
        self.run, self.failed = self.run + 1, set()
        self.running, self.stopped = True, False
        self.listener = threading.Thread(target=self._listen, daemon=True)
        self.listener.start()

    def _listen(self) -> None:
        while True:
            try:
                message = self.channel.recv()
            except (EOFError, OSError):
                break
            match message.pop("kind"):
                case "event":
                    self.record(**message)
                    if message["level"] == "error" and message["asset"]:
                        self.failed.add(message["asset"])
                case "step":
                    self.working = [a for a in self.assets if a.name in message["assets"]]
                    self.step, self.task = message["name"], 0
                case "task":
                    self.task = message["number"]
                case "question":
                    self.question = message["question"]
        code = self.process.wait()
        if code not in (0, 1) and not self.stopped:  # 1 : l'erreur a déjà été racontée
            self.record("Pipeline", f"La pipeline s'est arrêtée brutalement (code {code}), voir le terminal", level="error")
        self.question, self.ended, self.running = None, time.time(), False

    def record(self, tool: str, text: str, asset: str | None = None, level: str | None = None) -> None:
        self.events.appendleft({"time": time.strftime("%H:%M:%S"), "tool": tool, "text": text, "asset": asset, "level": level, "run": self.run})

    def asks(self, asset: Path, name: str | None = None) -> bool:
        question = self.question  # le fil qui écoute la pipeline peut la retirer entre deux lignes
        return bool(question) and asset in self.working and question["asset"] in (None, asset.name) and name in (None, question["name"])

    def answer(self, name: str, asset: Path, content: dict) -> None:
        if not self.asks(asset, name):
            raise ValueError("Cette question n'attend plus de réponse.")
        self.question = None  # un second clic ne doit pas répondre à la question suivante
        self.channel.send(content)

    def stop(self) -> None:
        """Comme Ctrl+C : la pipeline rend le GPU avant de finir. Jamais SIGTERM, qui sauterait cette étape."""
        if not self.running:
            return
        if not self.stopped:
            self.stopped = True
            self.record("Pipeline", "Arrêt demandé")
            try:
                os.killpg(self.process.pid, signal.SIGINT)
            except ProcessLookupError:  # elle vient de finir
                pass
        self.listener.join(STOP_MAX_WAIT_S)
        if self.running:
            raise ValueError("La pipeline ne s'arrête pas. Vérifie sur Colab que le GPU est bien rendu.")


job = Job()
lock = threading.Lock()  # un ordre à la fois


def find(slug: str) -> Path:
    for asset in assets():
        if asset.name == slug:
            return asset
    raise ValueError("Cet objet n'existe pas.")


def act(name: str, content: dict) -> dict:
    """Exécute un ordre de la page. ValueError : refusé, avec la raison à afficher."""
    if name == "settings":
        settings.write(content)
        return {}
    if name == "launch":
        _idle()
        settings.write(content)
        created = pipeline.create(content["objects"])
        job.start(created)
        return {"asset": created[0].name}

    asset = find(content["asset"])
    if name == "stop":
        job.stop()
    elif name == "resume":
        _idle()
        job.start(job.assets if asset in job.assets else [asset])
    elif name == "rerun":
        _idle()
        if content["step"] not in range(len(pipeline.PRODUCTS)):
            raise ValueError("Cette étape n'existe pas.")
        pipeline.reset(asset, content["step"])
        job.start([asset])
    elif name == "restart":
        if content["pass"] not in [int(path.name) for path in check.passes(asset)]:
            raise ValueError("Cette passe n'existe pas.")
        others = [a for a in job.assets if a != asset] if job.running else []
        job.stop()
        rebuild.restart(asset, content["pass"], content["message"])
        job.start([asset, *others])
    elif name in ("hero", "series") and not job.asks(asset, "hero"):
        _change_hero(asset, name, content)
    elif name in ("hero", "series", "drive", "front", "views"):
        job.answer("hero" if name == "series" else name, asset, content)
    else:
        raise ValueError("Ordre inconnu.")
    return {}


def _idle() -> None:
    if job.running:
        raise ValueError("Un travail est en cours : arrête-le d'abord.")


def _change_hero(asset: Path, name: str, content: dict) -> None:
    """Le héros était déjà choisi : tout ce qui en dépend est archivé, puis refait."""
    _idle()
    if not (asset / "request.json").is_file():
        raise ValueError("Ce héros a été déposé à la main : il n'y a pas de propositions.")
    if name == "hero" and f"p{content['number']}" not in media(asset):
        raise ValueError("Cette proposition n'existe pas.")
    if hero_ready(asset):
        pipeline.reset(asset, 1, also=("hero_cut.png", "hero.png"))
    if name == "hero":
        pick.keep(asset, content["number"])
    else:
        pick.new_series(asset, content["subject"])
    job.start([asset])


@lru_cache(maxsize=300)
def picture(path: Path, _time: int) -> bytes:
    """Une image allégée pour la page : les originaux pèsent jusqu'à 3 Mo."""
    with Image.open(path) as image:
        image.thumbnail((4000, 1400))  # large : la planche finale met quatre panneaux côte à côte
        content = io.BytesIO()
        image.save(content, "WEBP", quality=88)
    return content.getvalue()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=config.ROOT / "interface", **kwargs)

    def do_GET(self):
        if not self._local():
            return
        url = urlsplit(self.path)
        parts = [unquote(part) for part in url.path.strip("/").split("/")]
        try:
            if parts == ["data"]:
                self._json(snapshot(parse_qs(url.query).get("asset", [""])[0], job))
            elif parts == ["limits"]:
                label = parse_qs(url.query)["agent"][0]
                self._json(limits.read({name: key for key, name in settings.AGENTS.items()}[label]))
            elif parts[0] == "files" and len(parts) == 3:
                path = media(find(parts[1]))[parts[2]]
                self._send(200, "image/webp", picture(path, path.stat().st_mtime_ns), "max-age=31536000, immutable")
            elif parts[0] == "model" and len(parts) == 2:
                self._file(find(parts[1]) / "rebuild" / "model.glb")
            else:
                super().do_GET()
        except (KeyError, ValueError, FileNotFoundError):
            self.send_error(404)
        except (RuntimeError, subprocess.SubprocessError):  # le CLI n'a pas donné ses limites
            self.send_error(502)

    def do_POST(self):
        if not self._local():
            return
        # Une autre page web ne peut pas envoyer ce type sans une autorisation que ce serveur ne donne jamais.
        if self.headers.get_content_type() != "application/json" or int(self.headers["Content-Length"] or 0) > MAX_BODY:
            self.send_error(400)
            return
        content = json.loads(self.rfile.read(int(self.headers["Content-Length"] or 0)))
        try:
            with lock:
                self._json(act(self.path.removeprefix("/send/"), content))
        except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError) as error:
            self._json({"error": str(error) if isinstance(error, (ValueError, OSError, RuntimeError)) else "Demande incomplète."}, 400)

    def _local(self) -> bool:
        """Refuse une page extérieure qui aurait fait pointer son nom de domaine sur cette machine."""
        if self.headers["Host"] in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return True
        self.send_error(403)
        return False

    def _json(self, content: dict | list, status: int = 200) -> None:
        self._send(status, "application/json", json.dumps(content, ensure_ascii=False).encode(), "no-store")

    def _send(self, status: int, kind: str, content: bytes, cache: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(content)

    def _file(self, path: Path) -> None:
        with path.open("rb") as file:
            self.send_response(200)
            self.send_header("Content-Type", "model/gltf-binary")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            copyfileobj(file, self.wfile)

    def log_message(self, *args):  # la page interroge le serveur chaque seconde
        pass


def serve() -> None:
    address = f"http://127.0.0.1:{config.PORT}/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", config.PORT), Handler)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        print(f"L'interface tourne déjà : {address}")
        webbrowser.open(address)
        return
    closing = (signal.SIGTERM, signal.SIGHUP)

    def close(*_) -> None:  # terminal fermé : le GPU doit quand même être rendu
        for name in closing:
            signal.signal(name, signal.SIG_IGN)  # le terminal en envoie parfois deux
        raise KeyboardInterrupt

    for name in closing:
        signal.signal(name, close)
    print(f"Interface : {address} (Ctrl+C pour quitter)")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if job.running:
            with suppress(OSError):  # le terminal n'existe peut-être plus
                print("Arrêt du travail en cours, le GPU est rendu s'il y en a un...", flush=True)
        job.stop()
