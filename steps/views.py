"""Étape 3b : la repeinte. Flow repeint chaque rendu argile avec le héros en référence : views/attempts/<vue>_NN.png."""

import json
from pathlib import Path

import config
from services import flow
from state import save_png
from steps import clay

CAMERAS = {
    "front": "front view, looking straight at its front",
    "back": "back view, looking straight at its rear",
    "left": "side view of its left flank, a straight profile",
    "right": "side view of its right flank, a straight profile",
    "top": "top view, looking straight down from above",
    "bottom": "bottom view, looking straight up at its underside",
}
HIDDEN = ("back", "bottom")  # invisibles sur le héros : TRELLIS y invente une géométrie confuse, à redessiner
KEEP = """Keep the grey render's exact silhouette, proportions, camera and framing: every part, panel, opening and edge stays exactly where it is in the grey render."""
REDESIGN = """Keep the grey render's exact outer silhouette, proportions, camera and framing. Inside that outline the grey render is only a rough, unreliable placeholder: redesign its surface into clean, believable parts that fit the design of the colored illustration, rather than copying the blurry or melted shapes of the grey render."""
PROMPT = """[TASK]
Two reference images show the same object: a plain grey clay render of its 3D model, seen in an orthographic {camera}, and a colored three-quarter illustration. Object: {subject}.

[SHAPE]
{shape}

[DESIGN]
Paint it with the colors, materials, markings and surface details of the colored illustration. Areas that the illustration does not show get matching colors and details in the same style.

[LIGHTING & BACKGROUND]
Pure white background (#FFFFFF). Flat, even, shadowless studio lighting from all directions, with soft form shading and the same brightness inside seams and crevices as on open surfaces. The object floats in empty white space.

[COMPOSITION]
One single object, alone and complete, free of text, logos and labels."""


def attempts(asset: Path, view: str) -> list[Path]:
    return sorted((asset / "views" / "attempts").glob(f"{view}_*.png"))


def done(asset: Path) -> bool:
    return all(attempts(asset, view) for view in CAMERAS)


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if clay.done(a)]
    for a in assets:
        if a not in ready:
            print(f"[VUES] {a.name} : rendus argile manquants, objet ignoré.")
    paint({a: [view for view in CAMERAS if not attempts(a, view)] for a in ready})


def paint(todo: dict[Path, list[str]]) -> None:
    """Ajoute un essai à chaque vue demandée, {objet: vues} ; les essais précédents sont gardés."""
    todo = {asset: views for asset, views in todo.items() if views}
    if not todo:
        return
    with flow.open_page() as page:
        for asset, views in todo.items():
            print(f"[VUES] {asset.name} : {len(views)} vue(s) demandée(s) à Flow...", flush=True)
            request_file = asset / "request.json"  # absent si le héros a été déposé à la main
            request = json.loads(request_file.read_text()) if request_file.is_file() else {}
            wanted = request.get("image_model", config.IMAGE_MODELS[0])
            subject = request.get("subject", asset.name.replace("_", " "))
            (asset / "views" / "attempts").mkdir(exist_ok=True)
            for n, image in flow.generate(
                page,
                requests=[
                    (_prompt(view, subject), [asset / "views" / f"clay_{view}.png", asset / "hero.png"]) for view in views
                ],
                models=config.IMAGE_MODELS[config.IMAGE_MODELS.index(wanted):],
            ):
                save_png(image, _next_attempt(asset, views[n]))


def _prompt(view: str, subject: str) -> str:
    return PROMPT.format(camera=CAMERAS[view], subject=subject, shape=REDESIGN if view in HIDDEN else KEEP)


def _next_attempt(asset: Path, view: str) -> Path:
    last = max((int(path.stem.rpartition("_")[2]) for path in attempts(asset, view)), default=0)
    return asset / "views" / "attempts" / f"{view}_{last + 1:02d}.png"
