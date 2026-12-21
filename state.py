"""L'état d'un objet = les fichiers de son dossier : un fichier présent doit donc toujours être complet et à jour."""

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
