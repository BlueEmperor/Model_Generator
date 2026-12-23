"""Étape 1b : les propositions. Google Flow dessine une image par idée, ou plusieurs essais du même texte, dans proposals/<numéro>.png.

images.json garde le modèle et le message de chacune, ou `null` pour une image que Flow a oubliée."""

import json
from pathlib import Path

import config
import link
from services import flow
from state import hero_ready, load_json, pending, save_json, save_png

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
    asked = pending(asset)
    return not _missing(asset, asked) if asked else hero_ready(asset)


def run(assets: list[Path]) -> None:
    with flow.open_page() as page:
        for asset in assets:
            asked = pending(asset)
            missing = _missing(asset, asked)
            link.event("Flow", f"{len(missing)} image(s) demandée(s)", asset)
            (asset / "proposals").mkdir(exist_ok=True)
            references = [asset / "refs" / reference["file"] for reference in asked["references"]]
            for n, image, model, sent in flow.generate(
                page,
                requests=[(prompt, references) for prompt in _prompts(asset, asked, missing)],
                models=config.IMAGE_MODELS[config.IMAGE_MODELS.index(asked["image_model"]):],
            ):
                save_png(image, _file(asset, missing[n]))
                _note(asset, {str(missing[n]): {"model": model, "sent": sent}})
            close(asset)


def close(asset: Path) -> None:
    """Flow a fini : ce qu'il a oublié ne sera pas redemandé."""
    asked = pending(asset)
    missing = _missing(asset, asked)
    if len(missing) == asked["proposals"]:
        raise RuntimeError("Flow n'a rendu aucune image, relance l'étape pour réessayer.")
    _note(asset, dict.fromkeys(map(str, missing)))


def _note(asset: Path, images: dict[str, dict | None]) -> None:
    save_json(load_json(asset / "images.json") | images, asset / "images.json")


def _missing(asset: Path, asked: dict) -> list[int]:
    """Les numéros des images de cette série qui restent à dessiner."""
    settled = load_json(asset / "images.json")
    numbers = range(asked["first"], asked["first"] + asked["proposals"])
    return [n for n in numbers if str(n) not in settled and not _file(asset, n).is_file()]


def _file(asset: Path, number: int) -> Path:
    return asset / "proposals" / f"{number:02d}.png"


def _prompts(asset: Path, asked: dict, numbers: list[int]) -> list[str]:
    if asked["mode"] == "direct":
        return [asked["subject"]] * len(numbers)
    ideas = json.loads((asset / "ideas.json").read_text())
    return [_prompt(ideas[number - 1]) for number in numbers]


def _prompt(idea: dict) -> str:
    return f"[SUBJECT & DESIGN]\n{idea['title']}. {idea['brief']} Color palette: {idea['palette']}.\n\n{STYLE}"
