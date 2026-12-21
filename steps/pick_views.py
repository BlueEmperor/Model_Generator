"""Étape 3c : le choix des vues. Une planche montre les essais sous leur rendu argile ; on garde ou on redemande : views/<vue>.png."""

import re
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes

import board
import config
from state import save_png
from steps import clay, views

VIEWS = list(views.CAMERAS)  # la vue n° 1 est la première


def done(asset: Path) -> bool:
    return all((asset / "views" / f"{view}.png").is_file() for view in VIEWS)


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if clay.done(a)]
    for a in assets:
        if a not in ready:
            print(f"[CHOIX] {a.name} : rendus argile manquants, objet ignoré.")
    while ready:
        redo = {asset: _choose(asset) for asset in ready}
        views.paint(redo)
        ready = [asset for asset, wanted in redo.items() if wanted]


def _choose(asset: Path) -> list[str]:
    """Enregistre les vues gardées, ou rend celles à repeindre."""
    tries = {view: views.attempts(asset, view) for view in VIEWS}
    _show(asset, tries)
    print(f"\n{asset.name} — en rouge : la silhouette s'écarte du rendu argile.")
    while True:
        answer = input("Vide = garder le dernier essai de chaque vue, « 2.1 5.1 » = garder plutôt ces essais, « r 2 5 » = repeindre ces vues : ").lower().split()
        if answer[:1] == ["r"] and answer[1:] and all(re.fullmatch("[1-6]", n) for n in answer[1:]):
            return [VIEWS[int(n) - 1] for n in dict.fromkeys(answer[1:])]
        marks = {f"{n}.{t}": (view, file) for n, view in enumerate(VIEWS, start=1) for t, file in enumerate(tries[view], start=1)}
        if all(mark in marks for mark in answer):
            break
    if missing := [view for view in VIEWS if not tries[view]]:
        print(f"[CHOIX] Aucun essai pour : {', '.join(missing)}. Nouvelle demande à Flow, puis tous les choix seront à refaire.")
        return missing
    kept = {view: files[-1] for view, files in tries.items()} | dict(marks[mark] for mark in answer)
    for view, file in kept.items():
        (asset / "views" / "grid" / f"{view}.png").unlink(missing_ok=True)  # grille d'un choix précédent
        with Image.open(file) as image:
            save_png(image, asset / "views" / f"{view}.png")
    return []


def _show(asset: Path, tries: dict[str, list[Path]]) -> None:
    folder = asset / "views"
    rows = [[board.Tile(folder / f"clay_{view}.png", str(n), view) for n, view in enumerate(VIEWS, start=1)]]
    for t in range(max(map(len, tries.values()))):
        rows.append([])
        for n, (view, files) in enumerate(tries.items(), start=1):
            tile = None
            if t < len(files):
                iou = silhouette_iou(folder / f"clay_{view}.png", files[t])
                tile = board.Tile(files[t], f"{n}.{t + 1}", f"silhouette {iou:.2f}", "red" if iou < config.VIEW_MIN_IOU else "black")
            rows[-1].append(tile)
    board.show(folder / "board.png", rows)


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
