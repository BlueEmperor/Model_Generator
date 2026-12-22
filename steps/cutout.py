"""Étape 1d : le détourage. BiRefNet enlève le fond du héros choisi, sur la carte graphique : hero_cut.png."""

from pathlib import Path

import numpy as np
import onnxruntime
from PIL import Image
from pymatting import estimate_foreground_ml
from rembg import new_session, remove

import link
from state import save_png, setting


def done(asset: Path) -> bool:
    return (asset / "hero_cut.png").is_file()


def run(assets: list[Path]) -> None:
    onnxruntime.preload_dlls()  # bibliothèques CUDA installées par uv
    session = model = None
    for asset in sorted(assets, key=lambda a: setting(a, "CUTOUT_MODEL")):  # un seul modèle à la fois sur la carte
        if not (asset / "hero.png").is_file():
            link.event("Détourage", "hero.png manquant, objet ignoré", asset, "warning")
            continue
        if (wanted := setting(asset, "CUTOUT_MODEL")) != model:
            session = None  # libère la carte avant de charger le suivant
            session, model = new_session(wanted, providers=["CUDAExecutionProvider", "CPUExecutionProvider"]), wanted
        with Image.open(asset / "hero.png") as image:
            hero = image.convert("RGB")
        alpha = remove(hero, session=session, only_mask=True)
        # Recalcule la couleur des bords, sinon le fond blanc y laisse un liseré.
        colors = estimate_foreground_ml(np.asarray(hero) / 255, np.asarray(alpha) / 255)
        cut = Image.fromarray((colors * 255).clip(0, 255).astype(np.uint8))
        cut.putalpha(alpha)
        save_png(cut, asset / "hero_cut.png")
        link.event("Détourage", "Héros détouré", asset)
