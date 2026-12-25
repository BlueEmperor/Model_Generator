"""Galerie locale de Flux. Un nom d'image reste stable entre la galerie, les favoris et la corbeille."""

import hashlib
import io
import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image

import config
from state import load_json, save_json

_lock = threading.RLock()


def folder(trash=False):
    root = config.DATA / "flux"
    return root / "corbeille" if trash else root


def find(name: str, trash=False) -> Path:
    if isinstance(name, str) and re.fullmatch(r"[0-9]+\.webp", name):
        for parent in (folder(trash), folder(trash) / "favoris"):
            path = parent / name
            if path.is_file() and not path.is_symlink():
                return path
    raise ValueError("Cette image n’est plus disponible. Recharge la galerie.")


def _recipe(name):
    return folder() / "fiches" / Path(name).with_suffix(".json")


def _read(name):
    try:
        return json.loads(_recipe(name).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None  # Les images antérieures aux fiches restent consultables.


def reference(key):
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Référence invalide.")
    return folder() / "references" / key


def favorites():
    return sorted(path.name for path in folder().glob("favoris/*.webp"))


def gallery(trash=False, details=False, after=""):
    with _lock:
        root = folder(trash)
        kept = {p.name for p in root.glob("favoris/*.webp")}
        names = {p.name for p in root.glob("*.webp")} | kept
        return [dict(name=name, favorite=name in kept) | ({"meta": _read(name)} if details and name > after else {})
                for name in sorted(names) if re.fullmatch(r"[0-9]+\.webp", name)]


def hero(name):
    with _lock:
        return find(name).read_bytes(), (_read(name) or {}).get("prompt", "")


def parent(name, original):
    """Un import homonyme ne suffit pas à créer un lien."""
    with _lock:
        for trash in (False, True):
            try:
                path = find(name, trash)
            except ValueError:
                continue
            if path.read_bytes() == original:
                return name
    return None


_exploration = threading.Lock()


def explore(name, enlarge):
    # Une seule grande copie en mémoire, hors du verrou de la file et du GPU.
    with _exploration:
        content, prompt = hero(name)
        with Image.open(io.BytesIO(content)) as image:
            if not enlarge:
                from services.flux_analysis import analyse
                return analyse(image)
            width, height = image.size
            if width * height > 4_194_304 or max(image.size) > 4096:
                raise ValueError("Image trop grande pour un agrandissement ×2 (4 Mpx maximum en entrée).")
            copy = image.resize((width * 2, height * 2), Image.Resampling.LANCZOS)
            meta = dict(parent=name, upscale=2, prompt=prompt)
            return _save_image(copy, meta, None)


def recipe(name, original):
    with _lock:
        try:
            path = find(name)
        except ValueError:
            path = find(name, True)
        meta = _read(path.name)
        key = hashlib.sha256(original).hexdigest() if original else None
        if not meta or meta.get("reference") != key:
            raise ValueError("La fiche ou sa référence a changé. Reprends les réglages.")
        return meta


def styles():
    with _lock:
        return load_json(folder() / "styles.json")


def save_style(title, description, update, builtins):
    with _lock:
        title, description = " ".join(title.split()), " ".join(description.split())
        if not 1 <= len(title) <= 48 or not 1 <= len(description) <= 320:
            raise ValueError("Il faut un nom de 1 à 48 caractères et un style de 1 à 320 caractères.")
        custom = styles()
        if update is True:
            if title not in custom:
                raise ValueError("Style personnel introuvable.")
        elif any(title.casefold() == key.casefold() for key in (*builtins, *custom)):
            raise ValueError("Ce style existe déjà.")
        custom[title] = description
        folder().mkdir(parents=True, exist_ok=True)
        save_json(custom, folder() / "styles.json")
        return {"styles": custom, "title": title}


def collections():
    with _lock:
        return load_json(folder() / "collections.json")


def _save_collections(groups):
    folder().mkdir(parents=True, exist_ok=True)
    save_json(groups, folder() / "collections.json")


def collection(action, key="", title="", names=None):
    """Une image appartient au plus à un dossier. Les titres ne servent jamais de chemins."""
    with _lock:
        groups = collections()
        if action != "create" and key not in groups and not (action == "move" and key == ""):
            raise ValueError("Collection introuvable.")
        if action in ("create", "rename"):
            title = " ".join(title.split())
            if not title or len(title) > 80:
                raise ValueError("Choisis un nom de 1 à 80 caractères.")
            if action == "create":
                key = uuid4().hex
            if any(k != key and g["title"].casefold() == title.casefold() for k, g in groups.items()):
                raise ValueError("Cette collection existe déjà.")
            groups.setdefault(key, {"names": []})["title"] = title
        elif action == "remove":
            del groups[key]
        elif action != "move":
            raise ValueError("Action inconnue.")
        if action == "move" or (action == "create" and names is not None):
            selected = {path.name for path in _paths(names, False)}
            _unfile(groups, selected)
            if key:
                groups[key]["names"].extend(sorted(selected))
        _save_collections(groups)
        return {"groups": groups, "key": key}


def _unfile(groups, selected):
    for group in groups.values():
        group["names"] = [name for name in group["names"] if name not in selected]


def favorite(name, on):
    change([name], "favorite" if on else "unfavorite")


def _remove(paths):
    keys = set()
    for path in paths:
        meta = _read(path.name)
        if meta and meta.get("reference"):
            keys.add(meta["reference"])
        path.unlink()
        _recipe(path.name).unlink(missing_ok=True)
    if keys:
        for path in (folder() / "fiches").glob("*.json"):
            keys.discard((_read(path.name) or {}).get("reference"))
            if not keys:
                return
        for key in keys:
            reference(key).unlink(missing_ok=True)


def _paths(names, trash):
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        raise ValueError("Sélection vide ou invalide.")
    return [find(name, trash) for name in dict.fromkeys(names)]


def change(names, action):
    """Valide le lot entier avant le premier déplacement. Seule la corbeille peut être purgée."""
    if action not in ("trash", "restore", "delete", "favorite", "unfavorite"):
        raise ValueError("Action inconnue.")
    with _lock:
        trash = action in ("restore", "delete")
        paths = _paths(names, trash)
        if action == "delete":
            groups = collections()
            _remove(paths)
            if groups:
                _unfile(groups, set(names))
                _save_collections(groups)
            return
        if action in ("favorite", "unfavorite"):
            target = folder() / "favoris" if action == "favorite" else folder()
            moves = [(path, target / path.name) for path in paths if path.parent != target]
        else:
            moves = [(path, folder(not trash) / path.relative_to(folder(trash))) for path in paths]
        for _, target in moves:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ValueError("L’image existe déjà à destination.")
        done = []
        try:
            for path, target in moves:
                path.rename(target)
                done.append((path, target))
        except OSError:
            for path, target in reversed(done):
                target.rename(path)
            raise


def archive(names, trash, output):
    with _lock, ZipFile(output, "w") as archive:
        recipes = {}
        for path in _paths(names, trash):
            archive.write(path, path.name)
            recipes[path.name] = _read(path.name)
        archive.writestr("parametres.json", json.dumps(recipes, ensure_ascii=False, indent=2))


def save(content, meta, original):
    with Image.open(io.BytesIO(content)) as image:
        return _save_image(image, meta, original)


def _save_image(image, meta, original):
    root = folder()
    (root / "fiches").mkdir(parents=True, exist_ok=True)
    name = f"{time.time_ns()}.webp"
    temporary = root / (name + ".tmp")
    try:
        meta["width"], meta["height"] = image.size
        image.save(temporary, "WEBP", quality=90)
        with _lock:
            meta["date"] = datetime.now(timezone.utc).isoformat()
            if original:
                key = hashlib.sha256(original).hexdigest()
                path = reference(key)
                path.parent.mkdir(exist_ok=True)
                if not path.exists():
                    path.with_suffix(".tmp").write_bytes(original)
                    path.with_suffix(".tmp").replace(path)
                meta["reference"] = key
            save_json(meta, _recipe(name))
            size = temporary.stat().st_size
            temporary.replace(root / name)
            if meta.get("upscale"):  # Créer une copie ne doit pas évincer sa source.
                return {"name": name, "meta": meta, "bytes": size, "expired": []}
            filed = {name for group in collections().values() for name in group["names"]}
            expired = sorted(p for p in root.glob("*.webp") if p.name not in filed and re.fullmatch(r"[0-9]+\.webp", p.name))[:-config.FLUX_KEEP]
            _remove(expired)
            return {"name": name, "meta": meta, "bytes": size, "expired": [p.name for p in expired]}
    finally:
        temporary.unlink(missing_ok=True)
