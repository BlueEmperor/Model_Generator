"""Le serveur de l'interface, sur cette machine seulement : il montre l'état des objets et pilote la pipeline."""

import base64
import errno
import io
import json
import os
import shutil
import signal
import subprocess
import webbrowser
from contextlib import suppress
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from PIL import Image

import check
import config
import pipeline
import projects
import settings
from jobs import Queue
from services import limits
from snapshot import live, media, snapshot
from state import card, hero_ready, origin, pending, title
from steps import clay, pick, pick_views, rebuild, trellis

MAX_BODY = 500_000_000  # les images de référence, ou un GLB importé
queue = Queue()


def act(name: str, content: dict) -> dict:
    """Exécute un ordre de la page, décrit dans `replies` de interface/demo.js. ValueError : refusé, avec la raison à afficher."""
    if name == "machine":
        settings.write_machine(content["changes"])
    elif name == "select":
        projects.select(content["project"], content.get("asset"))
    elif name == "open":
        if content.get("copy"):  # le projet d'origine va changer de dossier ou de nom
            if active := queue.active():
                raise ValueError(f"« {title(active[0])} » est en cours de calcul : arrête-le d'abord, ou attends la fin.")
        return projects.open_folder(content["path"], content.get("copy"))
    elif name == "project" and "name" in content:
        return {"project": projects.create(content["name"])}
    elif name == "project":
        _change_project(_root(content), content)
    elif name == "create":
        created = projects.create_assets(_root(content), content["objects"], settings.latest())
        projects.select(content["project"], created[0].name)
        return {"asset": created[0].name}
    elif name == "enqueue":
        _enqueue(content["assets"])
    elif name == "continue":
        queue.resume()
    elif name in ASSET_ACTIONS:
        asset = projects.find(content["asset"])
        # La page montrait peut-être un état dépassé, ou un autre projet.
        if (content.get("project"), content.get("run")) != (projects.project_of(asset), card(asset)["run"]):
            raise ValueError("Cette exécution a changé. Vérifie l'objet, puis recommence.")
        if card(asset).get("group") and name not in GROUP_ACTIONS:
            raise ValueError("C'est un groupe de variantes : choisis l'une d'elles.")
        return ASSET_ACTIONS[name](asset, content) or {}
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


def _free(asset: Path) -> bool:
    """Arrête l'objet s'il calcule, avant de toucher à ses fichiers. Vrai si c'était le cas."""
    if not (job := queue.running(asset.name)):
        return False
    job.interrupt()
    job.wait()
    return True


def _enqueue(assets: list[str]) -> None:
    for asset in [projects.find(name) for name in assets]:
        if live(asset, queue)[1] == "ready":
            queue.add(asset)


def _start(asset: Path, content: dict) -> None:
    if live(asset, queue) != (content["step"], "ready"):
        raise ValueError("Cette étape n'est pas prête à démarrer.")
    queue.add(asset)


def _resume(asset: Path, _content: dict) -> None:
    if live(asset, queue)[1] not in ("stopped", "error"):
        raise ValueError("Cet objet n'a rien à reprendre pour l'instant.")
    queue.add(asset)


def _stop(asset: Path, _content: dict) -> None:
    if job := queue.running(asset.name):
        job.interrupt()
    elif asset.name in queue.waiting() and asset.name in queue.jobs:  # entre deux outils : la page le montrait encore en cours
        queue.remove(asset)
    else:  # la page montrait un calcul déjà fini
        raise ValueError("Cet objet n'est pas en cours de calcul.")


def _rerun(asset: Path, content: dict) -> None:
    if content["step"] not in range(len(pipeline.PRODUCTS)):
        raise ValueError("Cette étape n'existe pas.")
    pipeline.check_reset(asset, content["step"])  # avant d'enregistrer les réglages
    settings.write(asset, content.get("settings", {}))
    stopped = _free(asset)
    _reset(asset, content["step"])
    queue.add(asset, first=stopped)


def _reset(asset: Path, step: int, also: tuple[str, ...] = ()) -> None:
    pipeline.reset(asset, step, also)
    _new_version(asset)


def _new_version(asset: Path) -> None:
    projects.update(asset, version=card(asset)["version"] + 1, question=None, answer=None, failed=None)
    if (pending(asset) or {}).get("extra"):  # sinon elle passerait avant ce qui vient d'être demandé
        pick.abandon(asset)


def _duplicate(asset: Path, content: dict) -> dict:
    """Une copie indépendante, prête à refaire l'étape `step`. L'original peut continuer à calculer : ses étapes d'avant ne changent plus."""
    step = content["step"]
    if step not in range(len(pipeline.STEPS)) or not all(one.done(asset) for steps in pipeline.STEPS[:step] for one in steps):
        raise ValueError("Les étapes d'avant ne sont pas terminées : rien à dupliquer d'ici.")
    names = [name for products in pipeline.PRODUCTS[:step] for name in products if name != "drive.json"]  # une autre clé sur Drive au prochain calcul
    known = {name for steps in pipeline.STEPS[:step] for one in steps for name in settings.USED.get(one.__name__.removeprefix("steps."), [])}
    used = {name: value for name, value in card(asset)["used"].items() if name in known}
    copy = projects.copy_asset(asset, ["refs", *names], title=f"{title(asset)} · copie", parent=None, used=used)
    projects.select(content["project"], copy.name)
    return {"asset": copy.name}


def _variants(asset: Path, content: dict) -> dict:
    """Un objet indépendant par image choisie, réunis dans un groupe qui garde la galerie. Un objet qui a déjà un héros en devient une, intact."""
    choices, found = content["choices"], media(asset)
    if not choices or not all(f"p{choice['number']}" in found for choice in choices):
        raise ValueError("Cette proposition n'existe pas.")
    if not card(asset).get("group") and pending(asset) and (queue.running(asset.name) or asset.name in queue.waiting()):
        raise ValueError("Une série est en cours. Crée les variantes quand elle sera finie, ou arrête-la.")
    group, made = asset if card(asset).get("group") else projects.group_of(asset), []
    try:
        for choice in choices:
            made.append(projects.copy_asset(
                asset, ["refs", "ideas.json", "images.json"], lambda copy: pick.take(asset, choice["number"], copy),
                title=projects.title_from(choice["name"]), group=False, parent=None, used={},
            ))
            _take_request(made[-1])
        if not group and hero_ready(asset):
            group = projects.copy_asset(
                asset, ["refs", "ideas.json", "images.json", "proposals", "request.json"], pick.forget,
                title=title(asset), group=True, used={},
            )
    except (OSError, ValueError, KeyError):  # tout ou rien
        for copy in made:
            shutil.rmtree(copy, ignore_errors=True)
        raise
    if not group:
        group = asset
        projects.update(asset, group=True, run=card(asset)["run"] + 1, question=None, failed=None)
    elif not projects.group_of(asset) and asset != group:
        projects.update(asset, parent=group.name)
    for copy in made:
        projects.update(copy, parent=group.name)
        if content["enqueue"]:
            queue.add(copy)
    projects.select(content["project"], group.name)
    return {"asset": group.name}


def _take_request(asset: Path) -> None:
    """La description et les références du héros deviennent celles de l'objet."""
    if (asked := origin(asset))["subject"]:  # None : une série d'avant, qui ne l'a pas gardée
        projects.update(asset, description=asked["subject"], references=asked["references"])


def _restart(asset: Path, content: dict) -> None:
    if content["pass"] not in [int(path.name) for path in check.passes(asset)]:
        raise ValueError("Cette passe n'existe pas.")
    stopped = _free(asset)
    rebuild.restart(asset, content["pass"], content["message"])
    _new_version(asset)
    queue.add(asset, first=stopped)


def _hero(asset: Path, content: dict) -> None:
    if f"p{content['number']}" not in media(asset):
        raise ValueError("Cette proposition n'existe pas.")
    _forget_hero(asset)
    pick.keep(asset, content["number"])
    _take_request(asset)
    queue.add(asset, first=True)


def _series(asset: Path, content: dict) -> None:
    """Le héros déjà choisi et tout ce qui en dépend restent : la série n'ajoute que des images."""
    if not (asset / "request.json").is_file():
        raise ValueError("Cet objet n'a pas encore de proposition.")
    if queue.running(asset.name) or asset.name in queue.waiting():
        raise ValueError("Cet objet calcule ou attend dans la file. Demande une série quand il aura fini, ou arrête-le.")
    if not (description := content["description"].strip()):
        raise ValueError("Il faut une description.")
    references = projects.save_references(asset, content["references"])
    settings.write(asset, {key: content[key] for key in ("mode", "model", "count")})
    if hero_ready(asset):
        question = card(asset).get("question")  # l'avant ou les vues attendront encore après
    else:
        question = None
        projects.update(asset, description=description, references=references)
    pick.new_series(asset, description, references)
    queue.add(asset, first=True, question=question)


def _abandon(asset: Path, _content: dict) -> None:
    if not (pending(asset) or {}).get("extra") or live(asset, queue)[1] not in ("stopped", "error"):
        raise ValueError("Cet objet n'a pas de série à abandonner.")
    pick.abandon(asset)
    projects.update(asset, failed=None)


def _import_hero(asset: Path, content: dict) -> None:
    """Le héros précédent et sa suite sont archivés ; un brut importé avant lui est gardé. Rien ne démarre."""
    name, data, _ = projects.image_from(content["file"])
    image, description = pick.read_import(data), content["description"].strip()
    _forget_hero(asset)
    pick.keep(asset, pick.add_import(asset, image, name, description))
    _take_request(asset)
    _imported(asset)


def _import_raw(asset: Path, content: dict) -> None:
    """L'ancien brut et sa suite sont archivés. Rien ne démarre."""
    data = base64.b64decode(content["file"]["url"].partition(",")[2])
    trellis.check_import(data)
    _free(asset)
    pipeline.set_aside(asset, 1)
    trellis.save_import(asset, str(content["file"]["name"]), data)
    _imported(asset)


def _imported(asset: Path) -> None:
    """D'autres résultats, et plus rien en attente : l'utilisateur lancera la suite lui-même."""
    if asset.name in queue.waiting():
        queue.remove(asset)
    _new_version(asset)
    projects.update(asset, run=card(asset)["run"] + 1)


def _forget_hero(asset: Path) -> None:
    """S'il était déjà choisi, tout ce qui en dépend est archivé, puis refait."""
    _free(asset)
    if hero_ready(asset):
        _reset(asset, 1, also=("hero_cut.png", "hero.png"))


def _front(asset: Path, content: dict) -> None:
    _asked(asset, "front")
    if content["view"] not in clay.TURNS:
        raise ValueError("Cette vue ne peut pas être l'avant.")
    projects.update(asset, answer={"name": "front", "view": content["view"]})
    queue.add(asset, first=True)


def _views(asset: Path, content: dict) -> None:
    _asked(asset, "views")
    if again := pick_views.choose(asset, content["keep"], content["redo"]):
        projects.update(asset, answer={"name": "views", **again})
    queue.add(asset, first=True)


def _asked(asset: Path, name: str) -> None:
    if live(asset, queue)[1] != "waiting" or queue.question(asset)["name"] != name:
        raise ValueError("Cette question n'attend plus de réponse.")


def _drive(asset: Path, content: dict) -> None:
    if not (job := queue.running(asset.name)):
        raise ValueError("Cette question n'attend plus de réponse.")
    job.answer("drive", content)


ASSET_ACTIONS = {
    "edit": lambda asset, content: projects.edit(asset, content["changes"]),
    "settings": lambda asset, content: settings.write(asset, content["changes"]),
    "auto": lambda asset, content: _auto(asset, content["step"], content["enabled"]),
    "start": _start, "resume": _resume, "rerun": _rerun, "restart": _restart, "duplicate": _duplicate, "variants": _variants,
    "importHero": _import_hero, "importRaw": _import_raw,
    "stop": _stop,
    "hero": _hero, "series": _series, "abandon": _abandon,
    "drive": _drive, "front": _front, "views": _views,
    "move": lambda asset, content: queue.move(asset, content["before"]),
    "dequeue": lambda asset, _content: queue.remove(asset),
}


GROUP_ACTIONS = {"edit", "settings", "resume", "stop", "series", "abandon", "variants", "move", "dequeue"}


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
                self._json(snapshot(query.get("project", [""])[0], query.get("asset", [""])[0], queue))
            elif parts == ["limits"]:
                label = parse_qs(url.query)["agent"][0]
                self._json(limits.read({name: key for key, name in settings.AGENTS.items()}[label]))
            elif parts[0] == "files" and len(parts) == 3:
                path = media(projects.find(parts[1]))[parts[2]]
                self._send(200, "image/webp", picture(path, path.stat().st_mtime_ns), "max-age=31536000, immutable")
            elif parts[0] == "model" and len(parts) in (2, 3):  # le modèle livré, une passe, ou "raw"
                asset = projects.find(parts[1])
                models = {"": asset / "rebuild" / "model.glb", "raw": trellis.raw_glb(asset) or asset / "trellis" / "raw.glb"}
                models |= {str(int(path.name)): path / "model.glb" for path in check.passes(asset)}
                self._file(models[parts[2] if len(parts) == 3 else ""])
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
            with queue.lock:
                answer = act(name, content)
                job = queue.jobs.get(content.get("asset"))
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
            shutil.copyfileobj(file, self.wfile)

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
        if queue.active():
            with suppress(OSError):  # le terminal n'existe peut-être plus
                print("Arrêt des calculs en cours, le GPU est rendu s'il y en a un...", flush=True)
        queue.close()
