"""Contrôle d'une reconstruction, lancé par l'agent à chaque passe : python check.py <dossier de l'objet>

Exécute rebuild/build.py dans Blender et range le résultat dans rebuild/passes/NN/ : modèle, rendus, planches et mesures.
"""

import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

import config
from services import blender
from steps import grid, trellis

SCRIPT = config.CODE / "blender_scripts" / "check_rebuild.py"
MEMORY = ["notes.md", "defauts.md", "critique_[0-9].md"]  # ce que l'agent et ses critiques écrivent, en motifs
PANEL = 1000  # largeur d'un panneau de planche, en pixels
CAPTION = 50


def passes(asset: Path) -> list[Path]:
    return sorted((asset / "rebuild" / "passes").glob("[0-9][0-9][0-9]"))


def defects(folder: Path) -> list[dict]:
    """La liste suivie dans defauts.md. Une IA l'écrit : une ligne illisible est ignorée, jamais refusée."""
    path, found = folder / "defauts.md", []
    if not path.is_file():
        return found
    for line in path.read_text(errors="replace").splitlines():
        line = line.replace("**", "").replace("\\|", "|").strip()
        cells = [cell.strip() for cell in line.removeprefix("|").removesuffix("|").split("|")]
        number = re.search("[0-9]{1,6}", cells[0])
        if not line.startswith("|") or len(cells) < 5 or not number:
            continue
        priority, state = re.search("[1-3]", cells[1]), cells[-1].strip("*_` ")
        found.append({
            "number": int(number[0]), "priority": int(priority[0]) if priority else 1, "zone": cells[2].strip("*_` "),
            "expected": " | ".join(cells[3:-1]), "state": state, "open": not state.lower().startswith(("écarté", "corrigé")),
        })
    return found


def check(asset: Path) -> Path:
    """Rend le dossier de la nouvelle passe ; il n'apparaît qu'une fois complet."""
    views, build = asset / "views", asset / "rebuild" / "build.py"
    last = passes(asset)
    folder = asset / "rebuild" / "passes" / f"{int(last[-1].name) + 1 if last else 1:03d}"
    partial = folder.with_name("en_cours")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    shutil.copyfile(build, partial / "build.py")
    for pattern in MEMORY:  # l'état du travail à cette passe, pour pouvoir en repartir (steps/rebuild.py)
        for path in build.parent.glob(pattern):
            shutil.copyfile(path, partial / path.name)
    with Image.open(views / "clay_front.png") as image:
        size = image.width  # celle des rendus argile à comparer, même si le réglage a changé depuis
    blender.run(SCRIPT, build, trellis.raw_glb(asset), views / "cameras.json", asset / "hero.png", partial, size)

    measures = json.loads((partial / "measures.json").read_text())
    silhouettes = measures["silhouettes"] = {}
    for view, camera in json.loads((views / "cameras.json").read_text())["views"].items():
        clay, painted = _rgb(views / f"clay_{view}.png"), _rgb(views / f"{view}.png")
        model, mask = _render(partial / f"render_{view}.png")
        difference, silhouettes[view] = _difference(clay.convert("L").point(lambda v: 255 if v < 240 else 0), mask)
        box = grid.object_box(ImageChops.darker(clay, difference))  # assez large pour le brut et pour le modèle
        panels = [grid.ruled(image.resize(clay.size), camera, box) for image in (painted, model, difference)]
        captions = [f"{view} : vue Flow", "reconstruction", f"brut / reconstruction : {silhouettes[view]}"]
        _sheet(panels, captions).save(partial / f"sheet_{view}.png")

    with Image.open(asset / "hero_cut.png") as image:
        hero_mask = image.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 127 else 0)
    model, mask = _render(partial / "render_hero.png")
    raw, raw_mask = _render(partial / "raw_hero.png")
    difference, silhouettes["hero"] = _difference(hero_mask.resize(mask.size), mask)
    _, silhouettes["hero_brut"] = _difference(hero_mask.resize(mask.size), raw_mask)
    captions = ["hero.png", "reconstruction", f"hero.png / reconstruction : {silhouettes['hero']}", f"brut vu par scene.camera : {silhouettes['hero_brut']}"]
    _sheet([_rgb(asset / "hero.png"), model, difference, raw], captions).save(partial / "sheet_hero.png")

    (partial / "measures.json").write_text(json.dumps(measures, indent=1, ensure_ascii=False))
    partial.rename(folder)
    return folder


def _rgb(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")


def _render(path: Path) -> tuple[Image.Image, Image.Image]:
    """Le rendu sur fond blanc et sa silhouette."""
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    mask = rgba.getchannel("A").point(lambda v: 255 if v > 127 else 0)
    return Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB"), mask


def _difference(reference: Image.Image, model: Image.Image) -> tuple[Image.Image, float]:
    """Gris : commun ; bleu : manque au modèle ; rouge : en trop. Et la part commune des deux silhouettes (1 = identiques)."""
    common = ImageChops.multiply(reference, model)
    image = Image.new("RGB", reference.size, "white")
    for color, mask in (((40, 90, 230), reference), ((220, 40, 40), model), ((175, 175, 175), common)):
        image.paste(color, mask=mask)
    return image, round(common.histogram()[255] / max(1, ImageChops.lighter(reference, model).histogram()[255]), 3)


def _sheet(panels: list[Image.Image], captions: list[str]) -> Image.Image:
    panels = [panel.resize((PANEL, round(panel.height * PANEL / panel.width))) for panel in panels]
    sheet = Image.new("RGB", (PANEL * len(panels), CAPTION + max(panel.height for panel in panels)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, (panel, caption) in enumerate(zip(panels, captions)):
        sheet.paste(panel, (n * PANEL, CAPTION))
        draw.text((n * PANEL + 16, CAPTION // 2), caption, fill="black", font=ImageFont.load_default(28), anchor="lm")
    return sheet


if __name__ == "__main__":
    done = check(Path(sys.argv[1]).resolve())
    print(f"{done}\n{(done / 'measures.json').read_text()}")
