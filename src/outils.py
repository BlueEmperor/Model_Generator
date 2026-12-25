"""Quatre outils pour l'agent de reconstruction, sans créer de passe : python outils.py <dossier de l'objet> <commande> ...

  zoom <vue> x0,y0,x1,y1 ... [--passe N]   la même zone de la référence et des passes, agrandie, et ses couleurs médianes
  coupe <X|Y|Z> <valeur> ...               contours du brut et de la reconstruction dans ce plan
  point x,y ...                            ce que touche un pixel de hero.png : le brut, et la pièce de la reconstruction
  apercu [x0,y0,x1,y1]                     build.py du moment, vu par la caméra du héros

Vues : hero, front, back, left, right, top, bottom. Zones en pixels de hero.png, ou de render_<vue>.png.
Les images vont dans rebuild/tmp/.
"""

import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import check
import config
from services import blender
from state import load_json
from steps import grid, pick_views, trellis

SCRIPT = config.CODE / "blender_scripts" / "outils.py"
AXES = "XYZ"
CUT = 1400  # côté de l'image d'une coupe, en pixels
STROKES = {"brut": ((165, 165, 165), 11), "reconstruction": ((0, 120, 60), 3)}  # (couleur, épaisseur) : le trait fin reste lisible sur le large

Picture = tuple[str, Image.Image, Image.Image]  # légende, image, masque de l'objet


def zoom(asset: Path, args: list[str]) -> None:
    older = None
    if "--passe" in args:
        at = args.index("--passe")
        older, args = " ".join(args[at + 1:at + 2]), args[:at] + args[at + 2:]
    view, *zones = args or [""]
    if view not in ("hero", *pick_views.VIEWS):
        raise ValueError(f"Vue « {view} » inconnue. Vues : hero, {', '.join(pick_views.VIEWS)}.")
    passes = check.passes(asset)
    if not passes:
        raise ValueError("Aucune passe à regarder : lance d'abord le contrôle, ou utilise « apercu ».")
    chosen = [folder for folder in passes if older and folder.name == older.zfill(3)]
    if older is not None and not chosen:
        raise ValueError(f"Passe « {older} » introuvable. Passes : {', '.join(folder.name for folder in passes)}.")
    pictures = [_reference(asset, view), *(_pass(folder, view) for folder in dict.fromkeys([*chosen, passes[-1]]))]
    if not zones:
        raise ValueError("Zone manquante : x0,y0,x1,y1 en pixels.")
    _compare(pictures, zones, _output(asset, f"zoom_{view}_{zones[0]}.png"))


def coupe(asset: Path, args: list[str]) -> None:
    axis, *values = args or [""]
    if axis.upper() not in tuple(AXES) or not values:
        raise ValueError("Attendu : coupe <X, Y ou Z> <valeur> ..., par exemple « coupe Z -0.1 0.2 ».")
    cut = AXES.index(axis.upper())
    across, up = (i for i in range(3) if i != cut)
    result = _blender("coupe", asset, cut, *(_numbers(value, 1, float)[0] for value in values))
    for value, sections in zip(values, result["sections"]):
        print(f"{AXES[cut]} = {value}")
        found = {}
        for name, segments in sections.items():
            if segments:
                found[name] = np.array(segments)  # (segment, bout, axe)
                low, high = found[name].min((0, 1)), found[name].max((0, 1))
                print(f"  {name:<15}", "   ".join(f"{AXES[i]} {low[i]:+.4f} à {high[i]:+.4f} (étendue {high[i] - low[i]:.4f})" for i in (across, up)))
            else:
                print(f"  {name:<15} rien à cette cote ; l'objet va de {' à '.join(f'{limit:+.4f}' for limit in result['extents'][name])} sur {AXES[cut]}")
        if found:
            path = _output(asset, f"coupe_{AXES[cut]}_{value}.png")
            _section(found, across, up, f"{AXES[cut]} = {value}").save(path)
            print(f"  {path}")


def point(asset: Path, args: list[str]) -> None:
    if not args:
        raise ValueError("Pixel manquant : x,y dans hero.png.")
    pixels = [_numbers(pixel, 2, int) for pixel in args]
    with Image.open(asset / "hero.png") as image:
        width, height = image.size
    for text, (x, y) in zip(args, pixels):
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"Pixel « {text} » hors de hero.png ({width} × {height}).")
    for text, hits in zip(args, _blender("point", asset, *(value for pixel in pixels for value in pixel))):
        print(text)
        for name, hit in hits.items():
            where = "   ".join(f"{axis} {value:+.4f}" for axis, value in zip(AXES, hit["place"])) if hit else "rien"
            print(f"  {name:<15} {where}" + (f"   pièce « {hit['part']} »" if hit and name == "reconstruction" else ""))
        if all(hits.values()):
            gap = hits["reconstruction"]["distance"] - hits["brut"]["distance"]
            print(f"  {'écart':<15} {abs(gap):.4f}, reconstruction {'plus loin' if gap > 0 else 'plus près'} de la caméra")


def apercu(asset: Path, args: list[str]) -> None:
    if len(args) > 1:
        raise ValueError("Une seule zone à la fois : apercu [x0,y0,x1,y1].")
    pictures = [_reference(asset, "hero"), *(_pass(folder, "hero") for folder in check.passes(asset)[-1:])]
    zones = args or [f"0,0,{pictures[0][1].width},{pictures[0][1].height}"]
    _zone(zones[0], pictures[0][1].size)  # une faute de frappe se voit avant d'attendre Blender
    path = _output(asset, "apercu.png")
    blender.run(SCRIPT, "apercu", asset / "rebuild" / "build.py", asset / "views", asset / "hero.png", path)
    print(path)
    _compare([*pictures, ("build.py actuel", *check._render(path))], zones, _output(asset, "apercu_planche.png"))


def _blender(command: str, asset: Path, *wanted: float) -> dict | list:
    raw = trellis.raw_glb(asset)
    if not raw:
        raise ValueError("Brut introuvable : trellis/*/raw.glb.")
    turn = load_json(asset / "views" / "cameras.json")["turn"]
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "resultat.json"
        blender.run(SCRIPT, command, asset / "rebuild" / "build.py", asset / "views", asset / "hero.png", output, raw, turn, *wanted)
        return json.loads(output.read_text())


def _output(asset: Path, name: str) -> Path:
    folder = asset / "rebuild" / "tmp"
    folder.mkdir(exist_ok=True)
    return folder / name


def _numbers(text: str, count: int, kind: type) -> list:
    try:
        values = [kind(part) for part in text.split(",")]
    except ValueError:
        values = []
    if len(values) != count:
        raise ValueError(f"« {text} » illisible : {'un nombre attendu' if count == 1 else f'{count} nombres entiers attendus, séparés par des virgules sans espace'}.")
    return values


def _zone(text: str, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """La zone écrite, ramenée dans l'image."""
    x0, y0, x1, y1 = _numbers(text, 4, int)
    zone = max(0, x0), max(0, y0), min(size[0], x1), min(size[1], y1)
    if zone[0] >= zone[2] or zone[1] >= zone[3]:
        raise ValueError(f"Zone « {text} » vide ou hors de l'image ({size[0]} × {size[1]}) : attendu x0,y0,x1,y1, avec x0 < x1 et y0 < y1.")
    return zone


def _reference(asset: Path, view: str) -> Picture:
    if view == "hero":
        with Image.open(asset / "hero_cut.png") as image:
            return "hero.png", check._rgb(asset / "hero.png"), image.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 127 else 0)
    clay = check._rgb(asset / "views" / f"clay_{view}.png")  # la vue Flow n'a pas de transparence : son contour est celui du brut
    return f"vue Flow {view}", check._rgb(asset / "views" / f"{view}.png"), clay.convert("L").point(lambda v: 255 if v < 240 else 0)


def _pass(folder: Path, view: str) -> Picture:
    return f"passe {folder.name}", *check._render(folder / f"render_{view}.png")


def _compare(pictures: list[Picture], zones: list[str], path: Path) -> None:
    """Une rangée par zone, un panneau par image, et la couleur médiane de l'objet dans chacun."""
    size = pictures[-1][1].size  # celle du dernier rendu : les zones y sont écrites
    rows = []
    for zone in [_zone(text, size) for text in zones]:
        name = ",".join(map(str, zone))
        print(name)
        panels, captions = [], []
        for caption, image, mask in pictures:
            crop = image.resize(size).crop(zone)
            inside = np.asarray(crop)[np.asarray(mask.resize(size).crop(zone)) > 127]
            color = "#{:02x}{:02x}{:02x}".format(*np.median(inside, 0).astype(int)) if len(inside) else "que du fond"
            print(f"  {caption:<15} {color}")
            scale = check.PANEL / max(crop.size)
            crop = crop.resize([max(1, round(side * scale)) for side in crop.size])
            panel = Image.new("RGB", (check.PANEL, crop.height), "white")
            panel.paste(crop, ((check.PANEL - crop.width) // 2, 0))
            panels.append(panel)
            captions.append(f"{caption} : {color}")
        captions[0] = f"{name}   {captions[0]}"
        rows.append(check._sheet(panels, captions))
    sheet = Image.new("RGB", (rows[0].width, sum(row.height for row in rows)), "white")
    top = 0
    for row in rows:
        sheet.paste(row, (0, top))
        top += row.height
    sheet.save(path)
    print(path)


def _section(found: dict[str, np.ndarray], across: int, up: int, title: str) -> Image.Image:
    ends = np.concatenate([segments.reshape(-1, 3) for segments in found.values()])
    low, high = ends.min(0), ends.max(0)
    axes = np.eye(3)
    scale = float((high - low).max()) * 1.1 or 1.0  # la vue carrée d'une caméra droite, celle qu'attend grid.ruled
    camera = {"center": ((low + high) / 2).tolist(), "right": axes[across].tolist(), "up": axes[up].tolist(), "scale": scale}
    image = Image.new("RGB", (CUT, CUT), "white")
    for name, segments in found.items():
        color, width = STROKES[name]
        trace = Image.new("L", image.size)
        draw = ImageDraw.Draw(trace)
        places = (segments[:, :, [across, up]] - np.array(camera["center"])[[across, up]]) * (1, -1) * CUT / scale + CUT / 2
        for start, end in places.tolist():
            draw.line([*start, *end], fill=255)
        image.paste(color, mask=trace.filter(ImageFilter.MaxFilter(width)))  # épaissi après coup : un trait large hérisse les segments d'un pixel
    canvas = grid.ruled(image, camera, grid.object_box(image))
    sheet = Image.new("RGB", (max(canvas.width, 900), canvas.height + check.CAPTION), "white")
    sheet.paste(canvas, (0, check.CAPTION))
    draw, font, x = ImageDraw.Draw(sheet), ImageFont.load_default(28), 16
    for text, color in ((title, "black"), *((name, STROKES[name][0]) for name in found)):
        draw.text((x, check.CAPTION // 2), text, fill=color, font=font, anchor="lm")
        x += draw.textlength(text, font) + 60
    return sheet


if __name__ == "__main__":
    commands = {"zoom": zoom, "coupe": coupe, "point": point, "apercu": apercu}
    if len(sys.argv) < 3 or sys.argv[2] not in commands:
        sys.exit(__doc__)
    try:
        commands[sys.argv[2]](Path(sys.argv[1]).resolve(), sys.argv[3:])
    except (ValueError, RuntimeError, OSError) as error:  # le message suffit à l'agent, pas la trace de cet outil
        sys.exit(str(error))
