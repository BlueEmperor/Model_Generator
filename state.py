"""L'état d'un objet = les fichiers de son dossier : un fichier présent doit donc toujours être complet et à jour."""

import json
from pathlib import Path

from PIL import Image


def hero_ready(asset: Path) -> bool:
    """Héros choisi, ou déposé à la main (pas de request.json) : plus rien à inventer, dessiner ou choisir."""
    return (asset / "hero.png").is_file() or not (asset / "request.json").is_file()


def save_png(image: Image.Image, path: Path) -> None:
    """Le fichier n'apparaît qu'une fois complet, même si la pipeline est coupée pendant l'écriture."""
    partial = path.with_suffix(".tmp")
    image.save(partial, "PNG")
    partial.replace(path)


def save_json(content: object, path: Path) -> None:
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(content, indent=2, ensure_ascii=False))
    partial.replace(path)


def load_json(path: Path) -> dict:
    """Vide si le fichier n'existe pas."""
    return json.loads(path.read_text()) if path.is_file() else {}


def archive_slot(asset: Path, name: str) -> Path:
    """Le premier dossier libre archives/<name>_NN, à créer. L'agent de reconstruction ne voit pas archives/."""
    archives = asset / "archives"
    archives.mkdir(exist_ok=True)
    n = 1
    while (archives / f"{name}_{n:02d}").exists():
        n += 1
    return archives / f"{name}_{n:02d}"
