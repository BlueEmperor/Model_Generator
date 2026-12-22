"""Reprend les objets de assets/ dans un nouveau projet, sur une copie : assets/ est seulement lu.

Voir ce qui serait repris : uv run python -m migrate
Copier et ouvrir le projet : uv run python -m migrate "~/Documents/Projets_3D/Mes objets"
"""

import hashlib
import shutil
import sys
from pathlib import Path

import check
import config
import projects
import settings
from state import load_json, save_json
from steps import trellis

RECOGNIZED = ("request.json", "hero.png", "hero_cut.png")  # sans aucun des trois, un dossier n'est pas un objet


def inventory(source: Path) -> tuple[list[Path], list[Path]]:
    """Les objets, du plus ancien au plus récent, et ce qui n'en est pas."""
    if not source.is_dir():
        raise ValueError(f"« {source} » n'existe pas.")
    found = sorted(source.iterdir(), key=lambda p: (p.stat().st_mtime, p.name))
    objects = [p for p in found if p.is_dir() and any((p / name).is_file() for name in RECOGNIZED)]
    return objects, [p for p in found if p not in objects]


def describe(old: Path) -> str:
    parts = [
        f"{len(list((old / 'proposals').glob('[0-9]*.png')))} propositions" if (old / "proposals").is_dir() else "héros déposé à la main",
        "brut 3D" if trellis.done(old) else "", "vues" if (old / "views").is_dir() else "",
        f"{len(check.passes(old))} passes" if check.passes(old) else "", "modèle livré" if (old / "rebuild" / "model.glb").is_file() else "",
        "archives" if any((old / "archives").glob("*")) else "",
    ]
    return f"{old.name} : {', '.join(filter(None, parts))}, {_size(old) / 1e6:.0f} Mo"


def migrate(source: Path, root: Path) -> Path:
    """Copie, compare chaque fichier à l'original, puis ouvre le projet. Un échec ne laisse ni copie ni projet ouvert."""
    source, root = source.resolve(), root.expanduser().resolve()
    objects, _ = inventory(source)
    if not objects:
        raise ValueError(f"Aucun objet dans « {source} ».")
    if source == root or source in root.parents or root in source.parents:
        raise ValueError("Le projet doit être en dehors du dossier d'origine, et ne pas le contenir.")
    partial = root.with_name(f"{root.name}.partiel")
    for folder in (root, partial):
        if folder.exists():
            raise ValueError(f"« {folder} » existe déjà.")
    root.parent.mkdir(parents=True, exist_ok=True)
    needed, free = sum(map(_size, objects)), shutil.disk_usage(root.parent).free
    if free < needed * 1.1:
        raise ValueError(f"Il faut {needed / 1e9:.1f} Go pour la copie, il en reste {free / 1e9:.1f}.")

    projects.make(partial, root.name)
    try:
        for old in objects:
            asset = partial / "objets" / projects.new_id(old.name)
            shutil.copytree(old, asset, symlinks=True)
            if _contents(old) != _contents(asset):
                raise RuntimeError(f"La copie de « {old.name} » diffère de l'original.")
            save_json(_card(old), asset / "objet.json")
    except BaseException:  # Ctrl+C compris
        shutil.rmtree(partial)
        raise
    partial.rename(root)
    projects.open_folder(root)
    return root


def _card(old: Path) -> dict:
    """Ce que l'ancien dossier permet de savoir, et rien de plus : l'agent d'une ancienne reconstruction n'est noté nulle part."""
    request = load_json(old / "request.json")
    description = request.get("subject", "")
    title = " ".join((description or old.name.replace("_", " ")).split())
    known = {name: request[key] for name, key in (("IMAGE_MODEL", "image_model"), ("PROPOSALS", "proposals")) if key in request}
    return projects.new_card(
        title[:1].upper() + title[1:], description=description, created=old.stat().st_mtime,
        references=[{"name": path.name, "file": path.name} for path in sorted((old / "refs").glob("*"))],
        settings=settings.latest() | known, used=known,
        origin={"slug": old.name, "path": str(old)},  # l'ancien nom sur Drive, jamais suivi : il ne prouve pas que le résultat est le bon
    )


def _size(folder: Path) -> int:
    return sum(path.lstat().st_size for path in folder.rglob("*") if not path.is_dir())


def _contents(folder: Path) -> dict[Path, str]:
    """{chemin: empreinte}, dossiers vides et liens compris."""
    return {path.relative_to(folder): _print(path) for path in folder.rglob("*")}


def _print(path: Path) -> str:
    if path.is_symlink():
        return f"lien {path.readlink()}"
    if path.is_dir():
        return "dossier"
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


if __name__ == "__main__":
    try:
        found, others = inventory(config.ASSETS_DIR)
        for item in found:
            print("  " + describe(item))
        for item in others:
            print(f"  {item.name} : pas un objet, laissé de côté")
        if len(sys.argv) > 1:
            print("Copie et vérification...", flush=True)
            print(f"Projet ouvert : {migrate(config.ASSETS_DIR, Path(sys.argv[1]))}\n{config.ASSETS_DIR} n'a pas été modifié.")
        else:
            print('Rien n\'a été copié. Pour créer le projet : uv run python -m migrate "~/Documents/Projets_3D/Mes objets"')
    except (ValueError, RuntimeError, OSError) as error:
        sys.exit(str(error))
