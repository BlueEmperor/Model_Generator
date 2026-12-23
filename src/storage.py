"""La place que prend un projet, sur ce disque et sur Drive. Rien n'est supprimé sans un ordre de l'utilisateur."""

import json
import shutil
import subprocess
from contextlib import suppress
from pathlib import Path

import projects
from state import load_json, title
from steps import trellis

LISTING_MAX_WAIT_S = 120


def sizes(root: Path) -> dict:
    """En octets. Les objets dont les archives prennent le plus de place d'abord."""
    assets, archives, results = [], 0, 0
    for asset in projects.assets_in(root):
        kept = sum(projects.size(folder) for folder in _archives(asset))
        archives, results = archives + kept, results + projects.size(asset) - kept
        if kept:
            assets.append({"asset": asset.name, "archives": kept})
    trash = root / projects.TRASH
    return {
        "results": results, "archives": archives, "trash": projects.size(trash), "trashed": len(projects.assets_in(root, projects.TRASH)),
        "assets": sorted(assets, key=lambda one: -one["archives"]),
    }


def _archives(asset: Path) -> list[Path]:
    return [asset / name for name in ("archives", "archives.tmp")]  # le second : une suppression coupée


def purge_archives(asset: Path) -> None:
    _remember(asset)
    archives, partial = _archives(asset)
    shutil.rmtree(partial, ignore_errors=True)
    if archives.exists():
        archives.rename(partial)  # d'un coup : une archive à moitié supprimée ne doit pas pouvoir être restaurée
        shutil.rmtree(partial)


def empty_trash(root: Path) -> None:
    for asset in projects.assets_in(root, projects.TRASH):
        _remember(asset)
        (asset / "objet.json").unlink()  # à moitié supprimé, il ne doit pas pouvoir être restauré
    if (root / projects.TRASH).exists():
        shutil.rmtree(root / projects.TRASH)


# --- Drive ---

def _keys(asset: Path) -> set[str]:
    """Les calculs de cet objet, archives comprises. Dans un dossier copié, une clé reste à l'original."""
    found = set()
    for file in (asset / "drive.json", *asset.glob("archives/*/drive.json")):
        with suppress(ValueError, OSError):  # illisible : ses calculs ne seront pas reconnus, donc pas touchés
            saved = load_json(file)
            found |= {saved.get("key", ""), *saved.get("former", [])}
    return {key for key in found if key.startswith(f"{asset.name}-")}


def _remember(asset: Path) -> None:
    """Ce qui va disparaître du disque pourra encore être nettoyé sur Drive."""
    root = projects.root_of(asset)
    projects.update_project(root, drive=sorted({*projects.read(root).get("drive", []), *_keys(asset)}))


def _on_drive() -> dict[str, dict[str, int]]:
    """{calcul: {"inbox" ou "outbox": octets}}."""
    found = {}
    for place in ("inbox", "outbox"):
        try:
            listing = subprocess.run(["rclone", "lsjson", "-R", "--files-only", f"{trellis.DRIVE}/{place}"], capture_output=True, text=True, timeout=LISTING_MAX_WAIT_S)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Drive ne répond pas.") from None
        if listing.returncode == 3:  # ce dossier n'existe pas encore
            continue
        if listing.returncode:
            raise RuntimeError(f"Drive est inaccessible : {(listing.stderr.strip() or 'rclone ne dit pas pourquoi').splitlines()[-1]}")
        for file in json.loads(listing.stdout):
            sizes = found.setdefault(file["Path"].partition("/")[0], {})
            sizes[place] = sizes.get(place, 0) + max(0, file["Size"])
    return found


def remote(project: str, busy: set[str]) -> dict:
    """Ce que ce projet a laissé sur Drive, avec la raison de garder (`kept`) ce qui ne doit pas être supprimé. `busy` : les objets en calcul ou en file."""
    owners, alone, names, unfinished = {}, {}, {}, set()
    for id, root in projects.roots().items():
        for asset in projects.assets_in(root) + projects.assets_in(root, projects.TRASH):
            for key in _keys(asset):
                owners.setdefault(key, []).append(asset)
                alone.setdefault(key, set()).add(id)
            with suppress(ValueError, OSError):
                names[asset.name] = title(asset)
                if not trellis.done(asset):
                    unfinished.add(load_json(asset / "drive.json").get("key"))
        for key in projects.read(root).get("drive", []):
            alone.setdefault(key, set()).add(id)
    items, others = [], 0
    for key, places in _on_drive().items():
        if project not in alone.get(key, ()):
            others += 1
            continue
        slug = key.rpartition("-")[0]
        reason = (
            "partagé avec un autre projet" if len(alone[key]) > 1 or len(owners.get(key, ())) > 1
            else "calcul en cours ou en file" if slug in busy
            else "résultat pas encore récupéré" if key in unfinished
            else None
        )
        items.append({"key": key, "name": names.get(slug, slug), "size": sum(places.values()), "kept": reason, "places": list(places)})
    return {"items": items, "others": others}


def clean_drive(project: str, keys: list[str], busy: set[str]) -> None:
    """Supprime ces calculs, s'ils peuvent toujours l'être. RuntimeError : ce qui reste, à essayer de nouveau."""
    left = []
    for item in remote(project, busy)["items"]:
        if item["key"] in keys and not item["kept"]:
            done = [subprocess.run(["rclone", "purge", f"{trellis.DRIVE}/{place}/{item['key']}"], capture_output=True).returncode == 0 for place in item["places"]]
            if not all(done):
                left.append(item["name"])
    if left:
        raise RuntimeError(f"Encore sur Drive : {', '.join(left)}. Vérifie la connexion, puis réessaie.")
