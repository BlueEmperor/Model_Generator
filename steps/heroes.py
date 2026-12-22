"""Étape 1b : les propositions. Google Flow dessine une image par idée, dans proposals/<numéro de l'idée>.png."""

import json
from pathlib import Path

import config
import link
from services import flow
from state import hero_ready, save_png

# Prompt pensé pour TRELLIS : ce qui suit l'idée est identique pour toutes les images.
STYLE = """[STYLE]
Clean hard-surface 3D render, fully shaded, angular industrial design built from flat planar panels with sharp chamfered edges. Matte painted metal plates, satin-matte gunmetal framing, canopy painted as an opaque matte panel. Machined, factory-clean look with a few deep recessed panel lines between large, well-separated mechanical parts. Fully opaque matte materials everywhere; windows, screens and lights are painted as opaque matte color. Clear readable silhouette, sturdy parts, and surface details large enough to read at a glance.

[CAMERA]
3/4 front view from slightly above eye level (about 15 degrees), long-lens product shot with little perspective distortion. The whole object is visible, centered, filling about 75% of the frame width with even margins.

[LIGHTING & BACKGROUND]
Pure white background (#FFFFFF). Flat, even, shadowless studio lighting from all directions, with soft form shading and the same brightness inside seams and crevices as on open surfaces. The object floats in empty white space.

[COMPOSITION]
One single object, alone and complete, with plain unmarked surfaces (free of text, logos and labels)."""


def done(asset: Path) -> bool:
    return hero_ready(asset) or not _missing(asset)


def run(assets: list[Path]) -> None:
    with flow.open_page() as page:
        for asset in assets:
            missing = _missing(asset)
            link.event("Flow", f"{len(missing)} image(s) demandée(s)", asset)
            (asset / "proposals").mkdir(exist_ok=True)
            files = list(missing)
            request = json.loads((asset / "request.json").read_text())
            wanted = request["image_model"]
            # Les demandes d'avant les projets n'ont pas de liste : toutes les images de refs/ comptent.
            references = [asset / "refs" / name for name in request["references"]] if "references" in request else sorted((asset / "refs").glob("*"))
            for n, image in flow.generate(
                page,
                requests=[(_prompt(idea), references) for idea in missing.values()],
                models=config.IMAGE_MODELS[config.IMAGE_MODELS.index(wanted):],
            ):
                save_png(image, files[n])


def _missing(asset: Path) -> dict[Path, dict]:
    """Les idées de la série en cours sans image : {fichier attendu: idée}."""
    ideas = json.loads((asset / "ideas.json").read_text())
    request = json.loads((asset / "request.json").read_text())
    first = request["proposals"] * (request["series"] - 1) + 1
    files = {asset / "proposals" / f"{n:02d}.png": idea for n, idea in enumerate(ideas, start=1) if n >= first}
    return {file: idea for file, idea in files.items() if not file.is_file()}


def _prompt(idea: dict) -> str:
    return f"[SUBJECT & DESIGN]\n{idea['title']}. {idea['brief']} Color palette: {idea['palette']}.\n\n{STYLE}"
