"""Le serveur de l'interface, sur cette machine seulement : il montre l'état des objets et pilote la pipeline."""

import base64
import errno
import io
import json
import os
import shutil
import signal
import subprocess
import tempfile
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from PIL import Image

import check
import config
import history
import jobs
import pipeline
import projects
import settings
import storage
from services import flux, flux_library, limits
from snapshot import live, measured, media, snapshot
from state import card, hero_ready, load_json, origin, pending, title
from steps import clay, pick, pick_views, rebuild, trellis

MAX_BODY = 500_000_000  # les images de référence, ou un GLB importé
queue = jobs.Queue()


def act(name: str, content: dict) -> dict | Callable[[], dict | None]:
    """Exécute un ordre de la page, décrit dans `replies` de interface/demo.js. ValueError : refusé, avec la raison à afficher.

    Rend la réponse, ou de quoi l'obtenir si c'est long : à appeler sans le verrou.
    """
    if projects.moving and (content.get("project") in projects.moving and name != "select" or name == "open"):
        raise ValueError("Un projet est en cours de déplacement. Attends la fin.")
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
    elif name == "relocate":
        return _relocate(_root(content), content)
    elif name == "removeOld":
        return lambda: projects.remove_old(content["project"])
    elif name == "emptyTrash":
        storage.empty_trash(_root(content))
    elif name == "cleanDrive":
        _root(content)
        return lambda: storage.clean_drive(content["project"], content["keys"], _busy())
    elif name == "create":
        created = projects.create_assets(_root(content), content["objects"], settings.latest())
        projects.select(content["project"], created[0].name)
        return {"asset": created[0].name}
    elif name == "enqueue":
        _enqueue(content["assets"])
    elif name == "continue":
        queue.resume()
    elif name == "flux":
        return _flux(content)
    elif name in ("fluxPause", "fluxResume"):
        flux.control_series(content["series"], name == "fluxPause")
    elif name == "fluxLoad":
        if content["model"] not in config.FLUX_MODELS:
            raise ValueError("Ce modèle n'existe pas.")
        queue.load(content["model"])
    elif name == "fluxUnload":
        flux.stop(instance=content.get("instance"), series=content.get("series"))
    elif name == "fluxIdle":
        flux.configure(content["minutes"])
    elif name == "fluxPrompt":
        if not (prompt := content["prompt"].strip()):
            raise ValueError("Il faut un prompt.")
        return lambda: {"prompt": flux.improve(prompt)}
    elif name == "fluxStyle":
        return lambda: flux_library.save_style(content["title"], content["description"], content.get("update"), flux.STYLES)
    elif name == "fluxCollection":
        return lambda: flux_library.collection(**content)
    elif name == "fluxHero":
        root = _root(content)
        filename = content["name"]
        raw, description = flux_library.hero(filename)
        image = pick.read_import(raw)
        [asset] = projects.create_assets(root, [{"name": content["title"]}], settings.latest())
        _keep_import(asset, image, filename, description)
        projects.select(content["project"], asset.name)
        return {"project": content["project"], "asset": asset.name}
    elif name in ("fluxUpscale", "fluxAnalyse"):
        return lambda: flux_library.explore(content["name"], name == "fluxUpscale")
    elif name == "fluxImages":
        return lambda: flux_library.change(content["names"], content["action"])
    elif name == "fluxFavorite":
        flux.favorite(content["name"], content["favorite"])
    elif name in ASSET_ACTIONS:
        asset = projects.find(content["asset"], projects.TRASH if name == "untrash" else "objets")
        # La page montrait peut-être un état dépassé, ou un autre projet.
        if (content.get("project"), content.get("run")) != (projects.project_of(asset), card(asset)["run"]):
            raise ValueError("Cette exécution a changé. Vérifie l'objet, puis recommence.")
        if card(asset).get("group") and name not in GROUP_ACTIONS:
            raise ValueError("C'est un groupe de variantes : choisis l'une d'elles.")
        return ASSET_ACTIONS[name](asset, content) or {}
    else:
        raise ValueError("Ordre inconnu.")
    return {}


def _flux(content: dict) -> Callable[[], dict] | dict:
    """Une série explicite, ou une image pour les clients sans limite de série."""
    prompt, style, diversity = content["prompt"].strip(), content["style"], content["diversity"]
    qwen = content.get("qwen", False)
    if type(qwen) is not bool:
        raise ValueError("Option Qwen invalide.")
    seed = content.get("seed")
    if seed is not None and (type(seed) is not int or not 0 <= seed < 2**31):
        raise ValueError("Seed attendue entre 0 et 2147483647.")
    styles = flux.STYLES | flux_library.styles()
    if not prompt or style not in styles or type(diversity) is not int or diversity not in range(101):
        raise ValueError("Il faut un prompt, un style de la liste et une diversité de 0 à 100.")
    reference = projects.image_from(content["reference"])[1] if content.get("reference") else None
    replay = flux_library.recipe(content["replay"], reference) if content.get("replay") else None
    parent = replay.get("parent") if replay else None
    if reference and not replay:
        parent = flux_library.parent(content["reference"]["name"], reference)
    settings = dict(prompt=prompt, style=style, diversity=diversity, reference=reference, seed=seed,
                    description=styles[style], replay=replay, qwen=qwen, parent=parent)
    if "limit" in content:
        flux.start_series(content["instance"], content["limit"], settings)
        return {}
    number = flux.reserve(content.get("instance"))
    return lambda: flux.draw(number, **settings)


def _root(content: dict) -> Path:
    if root := projects.roots().get(content["project"]):
        return root
    raise ValueError("Ce projet est introuvable. S'il a changé de place, ouvre son nouveau dossier.")


def _busy() -> set[str]:
    return {*queue.names, *(asset.name for asset in queue.active())}


def _closed(asset: Path) -> None:
    """ValueError si l'objet calcule. Sinon, attend que son dernier processus ait fini de se fermer."""
    if queue.running(asset.name):
        raise ValueError(f"« {title(asset)} » est en cours de calcul : arrête-le d'abord, ou attends la fin.")
    if (job := queue.jobs.get(asset.name)) and job.running:
        job.wait()


def _relocate(root: Path, content: dict) -> Callable[[], dict]:
    project, target = content["project"], projects.destination(root, content["path"])
    for asset in projects.assets_in(root):
        _closed(asset)
    projects.moving.add(project)

    def move() -> dict:
        try:
            projects.relocate(root, target)
        finally:
            projects.moving.discard(project)
            with queue.lock:
                queue.advance()  # ses départs attendaient
        return {"old": str(root)}
    return move


def _change_project(root: Path, content: dict) -> None:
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


def _trash(asset: Path, content: dict) -> None:
    """Un groupe laisse ses variantes dans la bibliothèque, sauf si `variants` les emmène avec lui."""
    together = projects.variants_of(asset) if card(asset).get("group") and content.get("variants") else []
    for one in [*together, asset]:  # tout est vérifié avant de déplacer quoi que ce soit
        _closed(one)
    for one in [*together, asset]:
        if one.name in queue.waiting():
            queue.remove(one)
        projects.trash(one, asset.name if one != asset else None)


def _restore(asset: Path, content: dict) -> None:
    """Une ancienne reprise revient, et ce qu'elle remplace est archivé. Rien ne démarre."""
    archive = next((path for path in history.archives(asset) if path.name == content["archive"]), None)
    if archive and (reason := history.blocker(asset, archive)):
        raise ValueError(reason)  # avant d'interrompre un calcul
    _free(asset)
    projects.update(asset, used=history.restore(asset, content["archive"]))
    if load_json(asset / "request.json").get("chosen"):
        _take_request(asset)
    _imported(asset)


def _history(asset: Path) -> list[dict]:
    """Ses reprises, de la plus récente à la plus ancienne."""
    result = []
    for archive in history.archives(asset):
        done = measured(archive)
        image = history.picture(archive)
        result.append({
            "id": archive.name, "date": history.date(archive), "steps": sorted({step for step, _ in history.held(archive)}),
            "passes": len(done), "score": done[-1]["score"] if done else None, "model": rebuild.done(archive),
            "gallery": (archive / "request.json").is_file(), "used": settings.form(load_json(archive / "reglages.json")), "blocker": history.blocker(asset, archive),
            "picture": f"files/{quote(asset.name)}/{archive.name}?{image.stat().st_mtime_ns}" if image else None,
        })
    return result


def _duplicate(asset: Path, content: dict) -> dict:
    """Une copie indépendante, prête à refaire l'étape `step`, ou à continuer depuis `pass`. L'original peut continuer à calculer : ses étapes d'avant ne changent plus."""
    number = content.get("pass")
    step = pipeline.STEPS.index([rebuild]) if number else content["step"]
    if step not in range(len(pipeline.STEPS)) or not all(one.done(asset) for steps in pipeline.STEPS[:step] for one in steps):
        raise ValueError("Les étapes d'avant ne sont pas terminées : rien à dupliquer d'ici.")
    names = [name for products in pipeline.PRODUCTS[:step] for name in products if name != "drive.json"]  # une autre clé sur Drive au prochain calcul
    known = {name for steps in pipeline.STEPS[:step] for one in steps for name in settings.USED.get(one.__name__.removeprefix("steps."), [])}
    used = {name: value for name, value in card(asset)["used"].items() if name in known}
    if number:
        used = card(asset)["used"]  # l'agent aussi : ces passes sont les siennes
    fill = (lambda copy: rebuild.branch(asset, number, copy / "rebuild")) if number else (lambda copy: None)
    copy = projects.copy_asset(asset, ["refs", *names], fill, title=f"{title(asset)} · copie", parent=None, used=used)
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
    _keep_import(asset, image, name, description)


def _keep_import(asset: Path, image: Image.Image, name: str, description: str) -> None:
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
        _reset(asset, 1, also=pipeline.HERO)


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


def _export(asset: Path, _content: dict) -> None:
    if rebuild.exported(asset) is None:
        raise ValueError("Il n'y a pas de modèle livré à copier, ou le projet n'a pas de dossier de sortie.")
    rebuild.export(asset)


ASSET_ACTIONS = {
    "edit": lambda asset, content: projects.edit(asset, content["changes"]),
    "settings": lambda asset, content: settings.write(asset, content["changes"]),
    "auto": lambda asset, content: _auto(asset, content["step"], content["enabled"]),
    "start": _start, "resume": _resume, "rerun": _rerun, "restart": _restart, "duplicate": _duplicate, "variants": _variants,
    "importHero": _import_hero, "importRaw": _import_raw,
    "stop": _stop,
    "hero": _hero, "series": _series, "abandon": _abandon,
    "drive": _drive, "front": _front, "views": _views,
    "trash": _trash, "untrash": lambda asset, _content: projects.restore(asset), "restore": _restore,
    "purge": lambda asset, _content: storage.purge_archives(asset),
    "export": _export,
    "move": lambda asset, content: queue.move(asset, content["before"]),
    "dequeue": lambda asset, _content: queue.remove(asset),
}


GROUP_ACTIONS = {"edit", "settings", "resume", "stop", "series", "abandon", "variants", "move", "dequeue", "trash", "untrash", "purge"}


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
    file = False  # vrai pour un fichier de l'interface ; un Handler ne sert qu'une demande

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
                self._json(snapshot(query.get("project", [""])[0], query.get("asset", [""])[0], queue) | {"flux": flux.status()})
            elif parts == ["limits"]:
                label = parse_qs(url.query)["agent"][0]
                self._json(limits.read({name: key for key, name in settings.AGENTS.items()}[label]))
            elif parts == ["history"]:
                self._json(_history(projects.find(parse_qs(url.query)["asset"][0])))
            elif parts == ["storage"]:
                self._json(storage.sizes(projects.roots()[parse_qs(url.query)["project"][0]]))
            elif parts == ["drive"]:
                self._json(storage.remote(parse_qs(url.query)["project"][0], _busy()))
            elif parts == ["favorites"]:
                self._json(flux.favorites())
            elif parts == ["feed-styles"]:
                self._json({"builtins": flux.STYLES, "styles": flux_library.styles()})
            elif parts == ["feed-collections"]:
                self._json(flux_library.collections())
            elif parts == ["feed"]:
                query = parse_qs(url.query)
                self._json(flux.gallery("trash" in query, "details" in query, query.get("after", [""])[0]))
            elif parts[0] == "feed-reference" and len(parts) == 2:
                path = flux_library.reference(parts[1])
                with Image.open(path) as image:
                    mime = Image.MIME[image.format]
                self._send(200, mime, path.read_bytes(), "no-store")
            elif parts[0] == "feed" and len(parts) == 2:
                self._send(200, "image/webp", flux.find(parts[1], "trash" in parse_qs(url.query)).read_bytes(), "max-age=31536000, immutable")
            elif parts[0] == "files" and len(parts) == 3:
                asset = projects.find(parts[1])
                archive = next((path for path in history.archives(asset) if path.name == parts[2]), None) if parts[2].startswith("reprise_") else None
                path = history.picture(archive) if archive else media(asset)[parts[2]]
                self._send(200, "image/webp", picture(path, path.stat().st_mtime_ns), "max-age=31536000, immutable")
            elif parts[0] == "model" and len(parts) in (2, 3):  # le modèle livré, une passe, ou "raw"
                asset = projects.find(parts[1])
                models = {"": asset / "rebuild" / "model.glb", "raw": trellis.raw_glb(asset) or asset / "trellis" / "raw.glb"}
                models |= {str(int(path.name)): path / "model.glb" for path in check.passes(asset)}
                self._file(models[parts[2] if len(parts) == 3 else ""])
            else:
                self.file = True
                super().do_GET()
        except (KeyError, ValueError, FileNotFoundError):
            self.send_error(404)
        except (RuntimeError, subprocess.SubprocessError):  # le CLI n'a pas donné ses limites, ou Drive est injoignable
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
            if name == "fluxZip":
                with tempfile.TemporaryFile() as output:
                    flux_library.archive(content["names"], content.get("trash") is True, output)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", 'attachment; filename="flux.zip"')
                    self.send_header("Content-Length", str(output.tell()))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    output.seek(0)
                    shutil.copyfileobj(output, self.wfile)
                return
            with queue.lock:
                answer = act(name, content)
                job = queue.jobs.get(content.get("asset"))
            if callable(answer):  # long lui aussi
                answer = answer() or {}
            if name == "stop":  # sans le verrou : rendre le GPU est long, et la page peut servir pendant ce temps
                job.wait()
            self._json(answer)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError) as error:
            self._json({"error": str(error) if isinstance(error, (ValueError, OSError, RuntimeError)) else "Demande incomplète."}, 400)

    def end_headers(self):
        if self.file:  # un fichier de l'interface : sans ça, le navigateur mélange d'anciens et de nouveaux, et la page reste vide
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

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
    queue.check_gpu()  # une fois le port pris : un autre serveur ouvert se sert peut-être de ce GPU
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
        flux.stop()
        if config.GPU_FILE.is_file():
            with suppress(OSError):
                print(f"{jobs.GPU_UNSURE} Adresse : https://colab.research.google.com/", flush=True)
