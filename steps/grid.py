"""Étape 3d : la grille graduée. Rendus argile et vues reçoivent les coordonnées du modèle 3D : views/grid/."""

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from state import save_png
from steps import pick_views

MARGIN = 120  # bande blanche des graduations, en pixels
AXIS, MAJOR, MINOR = ((0, 60, 230, 200), 3), ((220, 0, 0, 150), 2), ((220, 0, 0, 70), 1)  # (couleur, épaisseur)


def done(asset: Path) -> bool:
    return all((asset / "views" / "grid" / f"{name}.png").is_file() for view in pick_views.VIEWS for name in (f"clay_{view}", view))


def run(assets: list[Path]) -> None:
    for asset in assets:
        if not pick_views.done(asset):
            print(f"[GRILLE] {asset.name} : vues manquantes, objet ignoré.")
            continue
        folder = asset / "views"
        (folder / "grid").mkdir(exist_ok=True)
        for view, camera in json.loads((folder / "cameras.json").read_text())["views"].items():
            with Image.open(folder / f"clay_{view}.png") as image:
                clay = image.convert("RGB")
            with Image.open(folder / f"{view}.png") as image:
                painted = image.convert("RGB").resize(clay.size)
            box = _object_box(clay)  # même cadrage pour les deux images : elles se superposent
            save_png(ruled(clay, camera, box), folder / "grid" / f"clay_{view}.png")
            save_png(ruled(painted, camera, box), folder / "grid" / f"{view}.png")
        print(f"[GRILLE] {asset.name} : vues graduées prêtes dans views/grid/.")


def _object_box(clay: Image.Image) -> tuple[int, int, int, int]:
    # Seuil : le tramage de Blender laisse des pixels presque blancs dans le fond.
    left, top, right, bottom = clay.convert("L").point(lambda v: 255 if v < 240 else 0).getbbox()
    pad = clay.width // 25
    return max(0, left - pad), max(0, top - pad), min(clay.width, right + pad), min(clay.height, bottom + pad)


def ruled(image: Image.Image, camera: dict, box: tuple[int, int, int, int]) -> Image.Image:
    """`image` recadrée sur `box`, avec une grille graduée dans les coordonnées du modèle (avant -Y, haut +Z)."""
    left, top, right, bottom = box
    canvas = Image.new("RGB", (right - left + 2 * MARGIN, bottom - top + 2 * MARGIN), "white")
    canvas.paste(image.crop(box), (MARGIN, MARGIN))
    draw = ImageDraw.Draw(canvas, "RGBA")
    font = ImageFont.load_default(28)
    per_pixel = camera["scale"] / image.width
    minor = _nice_step(max(right - left, bottom - top) * per_pixel / 8) / 2
    digits = max(0, -math.floor(math.log10(minor)))

    legend = []
    for name, vector, first, last, flip in (("droite", camera["right"], left, right, 1), ("haut", camera["up"], top, bottom, -1)):
        axis = max(range(3), key=lambda i: abs(vector[i]))
        sign = 1 if vector[axis] > 0 else -1
        center, direction = camera["center"][axis], sign * flip  # flip : les pixels descendent quand « haut » monte
        legend.append(f"{name} : {'+' if sign > 0 else '-'}{'XYZ'[axis]}")
        ends = sorted(center + direction * (pixel - image.width / 2) * per_pixel for pixel in (first, last))
        for k in range(math.ceil(ends[0] / minor), math.floor(ends[1] / minor) + 1):
            at = MARGIN - first + image.width / 2 + direction * (k * minor - center) / per_pixel
            color, width = AXIS if k == 0 else MINOR if k % 2 else MAJOR
            line = [(at, MARGIN), (at, canvas.height - MARGIN)] if flip == 1 else [(MARGIN, at), (canvas.width - MARGIN, at)]
            draw.line(line, fill=color, width=width)
            if k % 2 == 0:
                for position, anchor in zip(line, ("md", "ma") if flip == 1 else ("rm", "lm")):
                    draw.text(position, f" {k * minor:+.{digits}f} ", fill="black", font=font, anchor=anchor)
    draw.text((10, 30), "   ".join([*legend, f"pas : {minor:g}"]), fill="black", font=font, anchor="lm")
    return canvas


def _nice_step(target: float) -> float:
    """Le plus grand pas de la forme 1, 2 ou 5 × 10^n qui ne dépasse pas `target`."""
    base = 10 ** math.floor(math.log10(target))
    return max(m * base for m in (1, 2, 5) if m * base <= target)
