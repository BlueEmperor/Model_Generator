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
import projects
import settings
from services import limits
from snapshot import live, media, snapshot
from state import card, hero_ready, title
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
        self.paused = set()  # ceux qui l'ont quitté, devant une étape dont Auto est coupé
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
        self.run, self.failed, self.paused = self.run + 1, set(), set()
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
                    try:
                        for asset in self.working:
                            settings.started(asset, self.step)
                    except (OSError, ValueError, KeyError) as error:  # le travail continue, et ce fil doit l'écouter
                        self.record("Pipeline", f"Réglages utilisés non enregistrés : {error}", level="warning")
                case "pause":
                    self.paused.add(message["asset"])
                case "task":
                    self.task = message["number"]
                case "question":
                    self.question = message["question"]
        code = self.process.wait()
        if code not in (0, 1) and not self.stopped:  # 1 : l'erreur a déjà été racontée
            self.record("Pipeline", f"La pipeline s'est arrêtée brutalement (code {code}), voir le terminal", level="error")
        self.question, self.ended, self.running = None, time.time(), False

    def record(self, tool: str, text: str, asset: str | None = None, level: str | None = None) -> None:
        about = [asset] if asset else [a.name for a in self.assets]
        self.events.appendleft({"time": time.strftime("%H:%M:%S"), "tool": tool, "text": text, "assets": about, "level": level, "run": self.run})

    def active(self) -> list[Path]:
        return [asset for asset in self.assets if asset.name not in self.paused]

    def asks(self, asset: Path, name: str | None = None) -> bool:
        question = self.question  # le fil qui écoute la pipeline peut la retirer entre deux lignes
        return bool(question) and asset in self.working and question["asset"] in (None, asset.name) and name in (None, question["name"])

    def answer(self, name: str, asset: Path, content: dict) -> None:
        if not self.asks(asset, name):
            raise ValueError("Cette question n'attend plus de réponse.")
        self.question = None  # un second clic ne doit pas répondre à la question suivante
        self.channel.send(content)

    def stop(self) -> None:
        self.interrupt()
        self.wait()

    def interrupt(self) -> None:
        """Comme Ctrl+C : la pipeline rend le GPU avant de finir. Jamais SIGTERM, qui sauterait cette étape."""
        if self.running and not self.stopped:
            self.stopped = True
            self.record("Pipeline", "Arrêt demandé")
            try:
                os.killpg(self.process.pid, signal.SIGINT)
            except ProcessLookupError:  # elle vient de finir
                pass

    def wait(self) -> None:
        if not self.running:
            return
        self.listener.join(STOP_MAX_WAIT_S)
        if self.running:
            raise ValueError("La pipeline ne s'arrête pas. Vérifie sur Colab que le GPU est bien rendu.")


job = Job()
lock = threading.Lock()  # un ordre à la fois


def act(name: str, content: dict) -> dict:
    """Exécute un ordre de la page, décrit dans `replies` de interface/demo.js. ValueError : refusé, avec la raison à afficher."""
    if name == "machine":
        settings.write_machine(content["changes"])
    elif name == "select":
        projects.select(content["project"], content.get("asset"))
    elif name == "open":
        if content.get("copy"):  # le projet d'origine va changer de dossier ou de nom
            _idle()
        return projects.open_folder(content["path"], content.get("copy"))
    elif name == "project" and "name" in content:
        return {"project": projects.create(content["name"])}
    elif name == "project":
        _change_project(_root(content), content)
    elif name == "create":
        created = projects.create_assets(_root(content), content["objects"], settings.latest())
        projects.select(content["project"], created[0].name)
        return {"asset": created[0].name}
    elif name in ASSET_ACTIONS:
        asset = projects.find(content["asset"])
        # La page montrait peut-être un état dépassé, ou un autre projet.
        if content.get("project") not in (None, projects.project_of(asset)) or content.get("run") not in (None, card(asset)["run"]):
            raise ValueError("Cette exécution a changé. Vérifie l'objet, puis recommence.")
        ASSET_ACTIONS[name](asset, content)
    else:
        raise ValueError("Ordre inconnu.")
    return {}


def _root(content: dict) -> Path:
    if root := projects.roots().get(content["project"]):
        return root
    raise ValueError("Ce projet est introuvable. S'il a changé de place, ouvre son nouveau dossier.")


def _change_project(root: Path, content: dict) -> None:
    if Path(content.get("path", root)).expanduser() != root:
        raise ValueError("Pour déplacer un projet, déplace son dossier toi-même, puis ouvre-le à sa nouvelle place.")
    if "output" in content:
        output = settings.folder(content["output"]) if content["output"].strip() else ""
        if output:  # maintenant plutôt qu'après des heures de reconstruction
            place = next(path for path in (Path(output), *Path(output).parents) if path.exists())
            if not place.is_dir() or not os.access(place, os.W_OK):
                raise ValueError(f"Impossible d'écrire dans « {place} ».")
        projects.update_project(root, output=output)


def _idle(asset: Path | None = None) -> None:
    """Refuse si un travail est en cours. `asset` : le sien est accepté, et arrêté par celui qui appelle."""
    active = [a for a in job.active() if live(a, job)[1] not in ("done", "error")]
    if not active:  # plus rien à calculer : la pipeline finit de se fermer
        job.wait()
    if job.running and active != [asset]:
        names = " et ".join(f"« {title(a)} »" for a in active if a != asset)
        raise ValueError(f"Un travail est en cours{f' sur {names}' if names else ''} : arrête-le d'abord, ou attends la fin.")


def _launch(assets: list[Path]) -> None:
    for asset in assets:
        pipeline.prepare(asset)
    for asset in assets:
        projects.update(asset, run=card(asset)["run"] + 1)
    job.start(assets)


def _start(asset: Path, content: dict) -> None:
    _idle()
    if live(asset, job) != (content["step"], "ready"):
        raise ValueError("Cette étape n'est pas prête à démarrer.")
    _launch([asset])


def _resume(asset: Path, _content: dict) -> None:
    _idle()
    _launch([asset])


def _stop(asset: Path, _content: dict) -> None:
    if job.running and asset not in job.active():  # la page montrait un calcul déjà fini
        raise ValueError("Cet objet n'est pas en cours de calcul.")
    job.interrupt()


def _rerun(asset: Path, content: dict) -> None:
    _idle(asset)
    if content["step"] not in range(len(pipeline.PRODUCTS)):
        raise ValueError("Cette étape n'existe pas.")
    pipeline.check_reset(asset, content["step"])  # avant d'enregistrer les réglages
    settings.write(asset, content.get("settings", {}))
    job.stop()
    _reset(asset, content["step"])
    _launch([asset])


def _reset(asset: Path, step: int, also: tuple[str, ...] = ()) -> None:
    pipeline.reset(asset, step, also)
    projects.update(asset, version=card(asset)["version"] + 1)


def _restart(asset: Path, content: dict) -> None:
    if content["pass"] not in [int(path.name) for path in check.passes(asset)]:
        raise ValueError("Cette passe n'existe pas.")
    _idle(asset)
    job.stop()
    rebuild.restart(asset, content["pass"], content["message"])
    projects.update(asset, version=card(asset)["version"] + 1)
    _launch([asset])


def _hero(asset: Path, content: dict) -> None:
    if job.asks(asset, "hero"):
        job.answer("hero", asset, {"number": content["number"]})
        return
    _idle(asset)
    if f"p{content['number']}" not in media(asset):
        raise ValueError("Cette proposition n'existe pas.")
    job.stop()
    _forget_hero(asset)
    pick.keep(asset, content["number"])
    _launch([asset])


def _series(asset: Path, content: dict) -> None:
    description = content["description"].strip() or card(asset)["description"]
    if job.asks(asset, "hero"):
        projects.update(asset, description=description)
        job.answer("hero", asset, {"subject": description})
        return
    _idle(asset)
    if not (asset / "request.json").is_file():
        raise ValueError("Cet objet n'a pas encore de proposition.")
    job.stop()
    _forget_hero(asset)
    projects.update(asset, description=description)
    pick.new_series(asset, description)
    _launch([asset])


def _forget_hero(asset: Path) -> None:
    """Le héros était déjà choisi : tout ce qui en dépend est archivé, puis refait."""
    if hero_ready(asset):
        _reset(asset, 1, also=("hero_cut.png", "hero.png"))


ASSET_ACTIONS = {
    "edit": lambda asset, content: projects.edit(asset, content["changes"]),
    "settings": lambda asset, content: settings.write(asset, content["changes"]),
    "auto": lambda asset, content: _auto(asset, content["step"], content["enabled"]),
    "start": _start, "resume": _resume, "rerun": _rerun, "restart": _restart,
    "stop": _stop,
    "hero": _hero, "series": _series,
    "drive": lambda asset, content: job.answer("drive", asset, content),
    "front": lambda asset, content: job.answer("front", asset, content),
    "views": lambda asset, content: job.answer("views", asset, content),
}


def _auto(asset: Path, step: int, enabled: bool) -> None:
    """Enregistré seulement : la pipeline le lit au moment de passer à cette étape."""
    if step not in (1, 2, 3) or not isinstance(enabled, bool):
        raise ValueError("Cette étape n'a pas de démarrage automatique.")
    projects.update(asset, auto=[enabled if n == step else on for n, on in enumerate(card(asset)["auto"])])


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
                query = parse_qs(url.query)
                self._json(snapshot(query.get("project", [""])[0], query.get("asset", [""])[0], job))
            elif parts == ["limits"]:
                label = parse_qs(url.query)["agent"][0]
                self._json(limits.read({name: key for key, name in settings.AGENTS.items()}[label]))
            elif parts[0] == "files" and len(parts) == 3:
                path = media(projects.find(parts[1]))[parts[2]]
                self._send(200, "image/webp", picture(path, path.stat().st_mtime_ns), "max-age=31536000, immutable")
            elif parts[0] == "model" and len(parts) == 2:
                self._file(projects.find(parts[1]) / "rebuild" / "model.glb")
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
        name = self.path.removeprefix("/send/")
        try:
            with lock:
                answer = act(name, content)
            if name == "stop":  # sans le verrou : rendre le GPU est long, et la page peut servir pendant ce temps
                job.wait()
            self._json(answer)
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
