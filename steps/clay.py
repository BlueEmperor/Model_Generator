"""Étape 3a : les rendus argile. Blender rend les 6 faces du brut en gris, l'avant est vérifié : views/clay_<vue>.png."""

import shutil
from pathlib import Path

from PIL import Image

import board
import config
from services import blender
from state import save_png
from steps import trellis

SCRIPT = config.ROOT / "blender_scripts" / "clay_views.py"
TURNS = {"front": 0, "back": 180, "left": -90, "right": 90}  # rotation à appliquer si l'avant de l'objet apparaît sur cette vue


def done(asset: Path) -> bool:
    return (asset / "views" / "cameras.json").is_file()  # écrit en dernier, une fois l'avant confirmé


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if trellis.raw_glb(a) and any((a / f).is_file() for f in ("hero.png", "hero_cut.png"))]
    for a in assets:
        if a not in ready:
            print(f"[ARGILE] {a.name} : raw.glb ou héros manquant, objet ignoré.")
    for a in ready:
        shutil.rmtree(a / "views", ignore_errors=True)  # essais, vues et grilles faits avec une autre orientation
        if not (a / "hero.png").is_file():  # héros déposé déjà détouré : Flow a besoin d'un fond blanc
            with Image.open(a / "hero_cut.png") as image:
                cut = image.convert("RGBA")
            save_png(Image.alpha_composite(Image.new("RGBA", cut.size, "white"), cut).convert("RGB"), a / "hero.png")
        print(f"[ARGILE] {a.name} : rendu des 6 faces...", flush=True)
        _render(a, 0)
    for a in ready:
        _confirm_front(a)


def _render(asset: Path, turn: int) -> None:
    folder = asset / "views"
    folder.mkdir(exist_ok=True)
    blender.run(SCRIPT, trellis.raw_glb(asset), folder, turn, config.CLAY_SIZE, folder / "cameras.tmp")


def _confirm_front(asset: Path) -> None:
    folder = asset / "views"
    views = {str(n): view for n, view in enumerate(TURNS, start=1)}
    sides = [board.Tile(folder / f"clay_{view}.png", n, "") for n, view in views.items()]
    board.show(folder / "board.png", [[board.Tile(asset / "hero.png", "", "hero.png"), *sides]])
    while (answer := input(f"{asset.name} — numéro de la vue qui montre l'avant de l'objet (vide = 1) : ").strip() or "1") not in views:
        pass
    if turn := TURNS[views[answer]]:
        _render(asset, turn)
    (folder / "cameras.tmp").replace(folder / "cameras.json")
