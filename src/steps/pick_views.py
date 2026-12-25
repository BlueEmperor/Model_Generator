"""Étape 3c : le choix des vues. La page montre les essais et leur rendu argile ; `choose` garde ou redemande : views/<vue>.png."""

from pathlib import Path

import numpy as np
from PIL import Image

import link
from state import save_png, setting
from steps import clay, views

VIEWS = list(views.CAMERAS)


def done(asset: Path) -> bool:
    return all((asset / "views" / f"{view}.png").is_file() for view in VIEWS)


def run(assets: list[Path]) -> None:
    for asset in assets:
        if not clay.done(asset):
            link.event("Flow", "Rendus argile manquants, objet ignoré", asset, "warning")
            continue
        left = link.answer("views", asset) or {"kept": {}, "redo": {}}
        # Seulement celles sans nouvel essai depuis la demande : la peinture a pu être coupée en route.
        views.paint({asset: [view for view, count in left["redo"].items() if len(views.attempts(asset, view)) <= count]})
        if setting(asset, "AUTO_VIEWS"):
            low = _low(asset, left["kept"])
            if not low:
                choose(asset, _retained(asset, left["kept"]), [])
                link.event("Flow", "Six vues conformes, gardées automatiquement", asset)
                continue
            link.event("Flow", f"{len(low)} vue(s) à vérifier : absente, ou sous le seuil", asset, "warning")
        link.ask("views", kept=left["kept"])


def _retained(asset: Path, kept: dict[str, int]) -> dict[str, int]:
    """L'essai retenu pour chaque vue : celui déjà gardé, sinon le dernier. -1 si elle n'en a aucun."""
    return {view: kept.get(view, len(views.attempts(asset, view)) - 1) for view in VIEWS}


def _low(asset: Path, kept: dict[str, int]) -> list[str]:
    """Les vues absentes, ou sous le seuil de l'objet. À égalité, la vue passe."""
    return [
        view for view, n in _retained(asset, kept).items()
        if n < 0 or score(asset / "views" / f"clay_{view}.png", views.attempts(asset, view)[n]) < setting(asset, "VIEW_MIN_IOU")
    ]


def choose(asset: Path, keep: dict[str, int], redo: list[str]) -> dict | None:
    """Enregistre les six vues gardées, ou rend ce que `run` doit repeindre. ValueError si un essai n'existe pas."""
    tries = {view: views.attempts(asset, view) for view in VIEWS}
    if any(not tries[view] and view not in redo for view in VIEWS):
        raise ValueError("Une vue n'a aucun essai : demande sa repeinte.")
    again = {view: len(tries[view]) for view in VIEWS if view in redo}
    chosen = {view: keep.get(view) for view in VIEWS if view not in again}
    if not all(n in range(len(tries[view])) for view, n in chosen.items()):
        raise ValueError("Cet essai n'existe pas.")
    if again:
        return {"kept": chosen, "redo": again}
    for view, n in chosen.items():
        (asset / "views" / "grid" / f"{view}.png").unlink(missing_ok=True)  # grille d'un choix précédent
        with Image.open(tries[view][n]) as image:
            save_png(image, asset / "views" / f"{view}.png")
    return None


def score(clay_file: Path, painted_file: Path) -> float:
    """Ce que la page montre et ce que le seuil juge : trois décimales."""
    return round(float(silhouette_iou(clay_file, painted_file)), 3)


def silhouette_iou(clay_file: Path, painted_file: Path) -> float:
    """Part commune des deux silhouettes, sans recadrage : un objet décalé fausserait la lecture sur la grille."""
    from scipy.ndimage import binary_fill_holes  # lent à charger : seulement ici, pas à chaque départ de la pipeline

    masks = []
    for path in (clay_file, painted_file):
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("RGB").resize((512, 512)))
        masks.append(pixels.min(axis=2) < 240)  # tout ce qui n'est pas le fond blanc
    clay_mask, painted = masks
    painted |= binary_fill_holes(painted) & clay_mask  # un panneau peint en blanc n'est pas un trou
    return (clay_mask & painted).sum() / (clay_mask | painted).sum()
