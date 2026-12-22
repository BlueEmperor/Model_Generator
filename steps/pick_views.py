"""Étape 3c : le choix des vues. La page montre les essais et leur rendu argile ; on garde ou on redemande : views/<vue>.png."""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes

import link
from state import save_png
from steps import clay, views

VIEWS = list(views.CAMERAS)


def done(asset: Path) -> bool:
    return all((asset / "views" / f"{view}.png").is_file() for view in VIEWS)


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if clay.done(a)]
    for a in assets:
        if a not in ready:
            link.event("Flow", "Rendus argile manquants, objet ignoré", a, "warning")
    kept = {asset: {} for asset in ready}  # les choix déjà faits, que la page retrouve quand la question est reposée
    while ready:
        redo = {asset: _choose(asset, kept[asset]) for asset in ready}
        views.paint(redo)
        ready = [asset for asset, wanted in redo.items() if wanted]


def _choose(asset: Path, kept: dict[str, int]) -> list[str]:
    """Enregistre les vues gardées, ou rend celles à repeindre."""
    tries = {view: views.attempts(asset, view) for view in VIEWS}
    while True:
        answer = link.ask("views", asset, kept=dict(kept))
        redo = [view for view in VIEWS if view in answer["redo"] or not tries[view]]
        chosen = {view: answer["keep"].get(view) for view in VIEWS if view not in redo}
        if all(n in range(len(tries[view])) for view, n in chosen.items()):
            break
    kept.clear()
    kept.update(chosen)
    if redo:
        return redo
    for view, n in chosen.items():
        (asset / "views" / "grid" / f"{view}.png").unlink(missing_ok=True)  # grille d'un choix précédent
        with Image.open(tries[view][n]) as image:
            save_png(image, asset / "views" / f"{view}.png")
    return []


def silhouette_iou(clay_file: Path, painted_file: Path) -> float:
    """Part commune des deux silhouettes, sans recadrage : un objet décalé fausserait la lecture sur la grille."""
    masks = []
    for path in (clay_file, painted_file):
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("RGB").resize((512, 512)))
        masks.append(pixels.min(axis=2) < 240)  # tout ce qui n'est pas le fond blanc
    clay_mask, painted = masks
    painted |= binary_fill_holes(painted) & clay_mask  # un panneau peint en blanc n'est pas un trou
    return (clay_mask & painted).sum() / (clay_mask | painted).sum()
