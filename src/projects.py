"""Les projets : un dossier avec projet.json et objets/<id>/objet.json, où qu'il soit sur le disque.

Le serveur est seul à écrire ces deux fiches et la liste des projets connus. Les étapes les lisent, avec state.py.
"""

import base64
import hashlib
import io
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

import config
from state import card, file_name, load_json, save_json

FORMAT = 1  # à augmenter quand un ancien programme ne saurait plus lire un projet
REFERENCE_TYPES = {"PNG": "png", "JPEG": "jpg", "MPO": "jpg", "WEBP": "webp"}  # MPO : photo de téléphone, un JPEG qui en contient un second
MARGIN = 1_000_000_000  # octets à laisser libres après une copie
TRASH = "corbeille"  # dans le projet, à côté de objets/
moving = set()  # les projets en cours de déplacement : rien n'y change ni n'y démarre
moved = {}  # {projet: (son ancien dossier, ce qu'il contenait)}, jusqu'au redémarrage du serveur
writing = threading.RLock()  # les fiches sont relues puis réécrites : un seul fil à la fois


# --- Les projets connus de cette machine ---

def selection() -> dict:
    """Ce qui était affiché en dernier : {"project", "asset"}."""
    return {name: load_json(config.PROJECTS_FILE).get(name) or "" for name in ("project", "asset")}


def select(project: str, asset: str | None = None) -> None:
    if project not in roots():
        raise ValueError("Ce projet est introuvable.")
    if asset and project_of(find(asset)) != project:
        raise ValueError("Cet objet n'est pas dans ce projet.")
    with writing:
        save_json(load_json(config.PROJECTS_FILE) | {"project": project, "asset": asset or ""}, config.PROJECTS_FILE)


def queue() -> list[str]:
    """La file, tous projets confondus. Seul jobs.py la change."""
    return load_json(config.PROJECTS_FILE).get("queue", [])


def write_queue(names: list[str]) -> None:
    with writing:
        save_json(load_json(config.PROJECTS_FILE) | {"queue": names}, config.PROJECTS_FILE)


def known() -> dict[str, Path]:
    """Tous les projets déjà ouverts, même ceux dont le dossier a disparu."""
    return {id: Path(path) for id, path in load_json(config.PROJECTS_FILE).get("projects", {}).items()}


def roots() -> dict[str, Path]:
    """Ceux qui sont toujours à leur place."""
    return {id: root for id, root in known().items() if _is(root, id)}


def _is(root: Path, id: str) -> bool:
    try:
        return read(root)["id"] == id
    except (ValueError, OSError):
        return False


def read(root: Path) -> dict:
    """La fiche d'un projet. ValueError si ce dossier n'en est pas un."""
    if not (root / "projet.json").is_file():
        raise ValueError(f"« {root} » n'est pas un projet : il n'y a pas de projet.json.")
    try:
        project = load_json(root / "projet.json")
        id, version = project["id"], int(project["format"])
    except (ValueError, KeyError, TypeError):
        raise ValueError(f"« {root}/projet.json » est illisible.") from None
    if version > FORMAT:
        raise ValueError("Ce projet vient d'une version plus récente du programme.")
    if not isinstance(id, str) or (root / "objets").is_symlink() or not (root / "objets").is_dir():
        raise ValueError(f"« {root} » est incomplet : il lui faut un vrai dossier objets/, même vide.")
    return project


def create(name: str) -> str:
    """Crée un projet vide dans PROJECTS_DIR et l'ouvre."""
    if not (name := _line(name)):
        raise ValueError("Donne un nom au projet.")
    root = config.PROJECTS_DIR / file_name(name)
    make(root, name)
    return open_folder(root)["project"]


def make(root: Path, name: str) -> None:
    """Le dossier d'un nouveau projet, sans l'ouvrir."""
    _not_nested(root)
    if root.exists():
        raise ValueError(f"Le dossier « {root} » existe déjà. Choisis un autre nom, ou ouvre-le.")
    (root / "objets").mkdir(parents=True)
    save_json({"format": FORMAT, "id": secrets.token_hex(8), "name": name, "folders": [], "output": ""}, root / "projet.json")


def open_folder(path: str | Path, copy: str | None = None) -> dict:
    """Ouvre un projet, même déplacé à la main : {"project": son id}.

    S'il est la copie d'un projet toujours en place, rend {"copy": l'autre dossier} sans rien faire. Il faut alors choisir :
    copy="attach" remplace l'autre par celui-ci, copy="clone" en fait un projet à part, avec de nouveaux identifiants.
    """
    root = _absolute(path)
    id = read(root)["id"]
    _not_nested(root)
    if not all(os.access(folder, os.W_OK) for folder in (root, root / "objets")):
        raise ValueError(f"« {root} » n'est pas modifiable.")
    with writing:
        other = known().get(id)
        twin = other and _is(other, id) and not other.samefile(root)  # le même dossier, vu par un lien, n'est pas une copie
        if twin and copy not in ("clone", "attach"):
            return {"copy": str(other)}
        if other and (output := Path(read(root).get("output") or "")).is_relative_to(other):  # un dossier de sortie dans le projet le suit
            update_project(root, output=str(root / output.relative_to(other)))
        if twin and copy == "clone":
            id = _clone(root)
        saved = load_json(config.PROJECTS_FILE)
        save_json(saved | {"projects": saved.get("projects", {}) | {id: str(root)}, "project": id, "asset": ""}, config.PROJECTS_FILE)
    return {"project": id}


def _clone(root: Path) -> str:
    """De nouveaux identifiants partout. L'id du projet change en dernier : coupé en route, il suffit de recommencer."""
    assets = assets_in(root) + assets_in(root, TRASH)
    names = {asset.name: new_id(asset.name.rpartition("-")[0] or asset.name) for asset in assets}
    for asset in assets:
        with suppress(ValueError):  # fiche abîmée : l'objet reste signalé, comme dans l'original
            update(asset, parent=names.get(card(asset).get("parent")), group_trashed=names.get(card(asset).get("group_trashed")))
        asset.rename(asset.with_name(names[asset.name]))
    update_project(root, id=(id := secrets.token_hex(8)), drive=[])  # ses calculs sur Drive restent à l'original
    return id


def _absolute(path: str | Path) -> Path:
    if not (path := Path(path).expanduser()).is_absolute():
        raise ValueError("Il faut un chemin complet, qui commence par / ou ~.")
    return path.resolve()


def destination(root: Path, path: str) -> Path:
    """Le nouveau dossier demandé pour ce projet. ValueError s'il ne convient pas."""
    target = _absolute(path)
    _not_nested(target)
    if target.exists() or _partial(target).exists():
        raise ValueError(f"« {target if target.exists() else _partial(target)} » existe déjà. Choisis un dossier qui n'existe pas encore.")
    place = next(parent for parent in target.parents if parent.exists())
    if not place.is_dir() or not os.access(place, os.W_OK):
        raise ValueError(f"Impossible d'écrire dans « {place} ».")
    needed, free = size(root), shutil.disk_usage(place).free
    if free < needed + MARGIN:
        raise ValueError(f"Il faut {(needed + MARGIN) / 1e9:.1f} Go sur ce disque, il en reste {free / 1e9:.1f}.")
    return target


def _partial(target: Path) -> Path:
    return target.with_name(f"{target.name}.partiel")


def relocate(root: Path, target: Path) -> None:
    """Copie le projet, compare chaque fichier, puis l'ouvre à sa nouvelle place. L'ancien dossier reste intact, même après un échec."""
    partial = _partial(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(root, partial, symlinks=True)
        if (files := contents(root)) != contents(partial):
            raise RuntimeError("La copie diffère de l'original : le projet n'a pas bougé.")
        partial.rename(target)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    saved = selection()
    project = open_folder(target, "attach")["project"]
    moved[project] = (root, files)
    with suppress(ValueError):  # la page affiche peut-être un autre projet : la garder où elle est
        select(saved["project"], saved["asset"])


def remove_old(project: str) -> None:
    """Supprime l'ancien dossier d'un projet déplacé, si rien n'y a changé depuis la copie."""
    if project not in moved:
        raise ValueError("L'ancien dossier n'est plus connu. Supprime-le toi-même s'il ne sert plus.")
    root, files = moved[project]
    if root in known().values() or contents(root) != files:
        raise ValueError(f"« {root} » a changé ou sert encore : il n'a pas été supprimé.")
    shutil.rmtree(root)
    del moved[project]


def size(folder: Path) -> int:
    return sum(path.lstat().st_size for path in folder.rglob("*") if not path.is_dir())


def contents(folder: Path) -> dict[Path, str]:
    """{chemin: empreinte}, dossiers vides et liens compris."""
    return {path.relative_to(folder): _print(path) for path in folder.rglob("*")}


def _print(path: Path) -> str:
    if path.is_symlink():
        return f"lien {path.readlink()}"
    if path.is_dir():
        return "dossier"
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _not_nested(root: Path) -> None:
    for parent in root.parents:
        if (parent / "projet.json").exists():
            raise ValueError(f"Ce dossier est à l'intérieur d'un autre projet, « {parent} ».")


def update_project(root: Path, **changes) -> None:
    with writing:
        save_json(read(root) | changes, root / "projet.json")


# --- Les objets ---

def assets_in(root: Path, place: str = "objets") -> list[Path]:
    """Dans l'ordre de création. Un dossier sans objet.json n'est pas un objet. `place` : ou TRASH."""
    folders = [p for p in (root / place).glob("*") if (p / "objet.json").is_file() and not p.is_symlink()]
    return sorted(folders, key=lambda p: (_created(p), p.name))


def _created(asset: Path) -> float:
    try:
        return float(card(asset)["created"])
    except (ValueError, KeyError, TypeError, OSError):  # fiche abîmée : snapshot.py le signale
        return 0


def find(slug: str, place: str = "objets") -> Path:
    for root in roots().values():
        if (asset := next((a for a in assets_in(root, place) if a.name == slug), None)):
            return asset
    raise ValueError("Cet objet n'existe pas.")


def root_of(asset: Path) -> Path:
    return asset.parent.parent


def project_of(asset: Path) -> str:
    return read(root_of(asset))["id"]


def create_assets(root: Path, wanted: list[dict], values: dict) -> list[Path]:
    """Un brouillon par {"name", "references"}, avec les réglages `values`. Rien n'est écrit si une image est refusée."""
    ready = [(title_from(one["name"]), [image_from(reference) for reference in one.get("references", [])]) for one in wanted]
    if not ready:
        raise ValueError("Aucun objet à créer.")
    return [_create_asset(root, title, references, values) for title, references in ready]


def _create_asset(root: Path, title: str, references: list[tuple[str, bytes, str]], values: dict) -> Path:
    asset = root / "objets" / new_id(slugify(title))
    asset.mkdir()
    save_json(new_card(title, references=[_save(asset, *image) for image in references], settings=values), asset / "objet.json")
    return asset


def new_card(title: str, **known) -> dict:
    return {
        "format": FORMAT, "title": title, "description": "", "references": [], "folder": "", "parent": None, "group": False,
        "created": time.time(), "run": 0, "version": 1, "auto": [False, True, True, True], "settings": {}, "used": {},
    } | known


def group_of(asset: Path) -> Path | None:
    """Le groupe de cette variante. None s'il a disparu : elle reste un objet comme un autre."""
    parent = card(asset).get("parent")
    try:
        return asset.with_name(parent) if parent and card(asset.with_name(parent)).get("group") else None
    except (ValueError, OSError):  # fiche abîmée, signalée sur le groupe lui-même
        return None


def variants_of(group: Path) -> list[Path]:
    def parent(asset: Path) -> str | None:
        with suppress(ValueError, OSError):  # fiche abîmée : on ne sait pas
            return card(asset).get("parent")
    return [asset for asset in assets_in(root_of(group)) if parent(asset) == group.name]


def trash(asset: Path, group: str | None = None) -> None:
    """Vers corbeille/. `group` : celui avec lequel il part, et reviendra. Son dossier, son groupe et ses résultats restent dans sa fiche."""
    update(asset, group_trashed=group)
    (root_of(asset) / TRASH).mkdir(exist_ok=True)
    asset.rename(root_of(asset) / TRASH / asset.name)


def restore(asset: Path) -> None:
    """Le remet à sa place, avec les variantes parties en même temps que lui."""
    together = [one for one in assets_in(root_of(asset), TRASH) if one == asset or load_json(one / "objet.json").get("group_trashed") == asset.name]
    for one in together:
        place = root_of(one) / "objets" / one.name
        if place.exists():
            raise ValueError(f"« {place} » existe déjà.")
        one.rename(place)


def copy_asset(asset: Path, names: list[str], fill: Callable[[Path], None] = lambda copy: None, **changes) -> Path:
    """Un nouvel objet du même projet, avec ses propres copies de ces fichiers. Il n'a jamais calculé et n'attend rien.

    `fill` ajoute le reste. objet.json est écrit en dernier : coupée en route, la copie n'est pas un objet.
    """
    sources = [asset / name for name in names if (asset / name).exists()]
    needed = sum(path.stat().st_size for source in sources for path in (source, *source.rglob("*")))
    if shutil.disk_usage(asset).free < needed + MARGIN:
        raise ValueError("Il n'y a plus assez de place sur ce disque pour copier cet objet.")
    copy = asset.with_name(new_id(slugify(changes["title"])))
    copy.mkdir()
    try:
        for source in sources:
            (shutil.copytree if source.is_dir() else shutil.copy2)(source, copy / source.name)
        fill(copy)
        kept = {key: value for key, value in card(asset).items() if key not in ("question", "answer", "failed")}
        save_json(kept | {"created": time.time(), "run": 0, "version": 1} | changes, copy / "objet.json")
    except (OSError, ValueError):
        shutil.rmtree(copy, ignore_errors=True)
        raise
    return copy


def update(asset: Path, **changes) -> None:
    with writing:
        save_json(card(asset) | changes, asset / "objet.json")


def edit(asset: Path, changes: dict) -> None:
    """Titre (name), dossier de classement (folder), description et références. Aucun fichier de l'objet ne change de nom."""
    if unknown := changes.keys() - {"name", "folder", "description", "references"}:
        raise ValueError(f"Champ inconnu : {', '.join(unknown)}.")
    new = {}
    if "name" in changes:
        new["title"] = title_from(changes["name"])
    if "folder" in changes:
        new["folder"] = _line(changes["folder"])
    if "description" in changes:
        new["description"] = _text(changes["description"])
    if "references" in changes:
        new["references"] = save_references(asset, changes["references"])
    with writing:
        update(asset, **new)
        folders = read(root_of(asset))["folders"]
        if new.get("folder") and new["folder"] not in folders:
            update_project(root_of(asset), folders=[*folders, new["folder"]])


def save_references(asset: Path, wanted: list[dict]) -> list[dict]:
    """Les images que la page envoie, ou celles qu'elle tient de ce serveur."""
    kept = {f"ref-{path.name}": path.name for path in (asset / "refs").glob("*")}
    images = [kept.get(_key_of(asset, one["url"])) or image_from(one) for one in wanted]  # tout est vérifié avant d'écrire
    return [
        {"name": str(one["name"]), "file": image} if isinstance(image, str) else _save(asset, *image)
        for one, image in zip(wanted, images)
    ]


def _key_of(asset: Path, url: str) -> str | None:
    """La clé d'une image que ce serveur a donnée pour cet objet : files/<objet>/<clé>?<date>."""
    parts = [unquote(part) for part in urlsplit(url).path.strip("/").split("/")]
    return parts[2] if len(parts) == 3 and parts[:2] == ["files", asset.name] else None


def image_from(reference: dict) -> tuple[str, bytes, str]:
    """Le nom, le contenu et l'extension d'une image envoyée par la page : {"name", "url"}."""
    try:
        content = base64.b64decode(reference["url"].partition(",")[2])
        with Image.open(io.BytesIO(content)) as image:
            return str(reference["name"]), content, REFERENCE_TYPES[image.format]
    except (OSError, KeyError, ValueError):
        raise ValueError(f"« {reference.get('name')} » n'est pas une image PNG, JPG ou WebP.") from None


def _save(asset: Path, name: str, content: bytes, extension: str) -> dict:
    # Nommée d'après son contenu et jamais effacée : une demande déjà partie peut encore s'en servir.
    file = f"{hashlib.sha256(content).hexdigest()[:16]}.{extension}"
    (asset / "refs").mkdir(exist_ok=True)
    partial = asset / "refs.tmp"
    partial.write_bytes(content)
    partial.replace(asset / "refs" / file)
    return {"name": name, "file": file}


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def new_id(base: str) -> str:
    """Le nom du dossier, qui ne changera plus : lisible au début, unique à la fin."""
    return f"{base[:40].strip('_') or 'objet'}-{secrets.token_hex(3)}"


def title_from(value: str) -> str:
    if not (title := _line(value)):
        raise ValueError("Il faut un titre.")
    return title


def _line(value: str) -> str:
    return " ".join(_text(value).split())


def _text(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Il faut un texte.")
    return value.strip()
