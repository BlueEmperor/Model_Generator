"""Étape 1d : le détourage. BiRefNet enlève le fond du héros choisi, sur la carte graphique : hero_cut.png."""

import signal
from pathlib import Path

import numpy as np
from PIL import Image

import link
from state import save_png, setting


def done(asset: Path) -> bool:
    return (asset / "hero_cut.png").is_file()


def run(assets: list[Path]) -> None:
    # Ici et pas en haut : 0,6 s, que chaque processus de la pipeline paierait. Pendant ce temps, numba avalerait un « Arrêter » : mourir tout de suite.
    before = signal.signal(signal.SIGINT, signal.SIG_DFL)
    import onnxruntime
    from onnxruntime.capi.onnxruntime_pybind11_state import Fail, RuntimeException
    from pymatting import estimate_foreground_ml
    signal.signal(signal.SIGINT, before)

    onnxruntime.preload_dlls()  # bibliothèques CUDA installées par uv
    for asset in assets:
        if not (asset / "hero.png").is_file():
            link.event("Détourage", "hero.png manquant, objet ignoré", asset, "warning")
            continue
        with Image.open(asset / "hero.png") as image:
            hero = image.convert("RGB")
        try:
            alpha = _alpha(hero, asset, "CUDAExecutionProvider", "CPUExecutionProvider")
        except (Fail, RuntimeException):  # il faut environ 6,3 Go, et d'autres programmes se servent de la carte
            link.event("Détourage", "Carte graphique trop occupée : détourage sur le processeur, un peu plus long", asset, "warning")
            alpha = _alpha(hero, asset, "CPUExecutionProvider")
        # Recalcule la couleur des bords, sinon le fond blanc y laisse un liseré.
        colors = estimate_foreground_ml(np.asarray(hero) / 255, np.asarray(alpha) / 255)
        cut = Image.fromarray((colors * 255).clip(0, 255).astype(np.uint8))
        cut.putalpha(alpha)
        save_png(cut, asset / "hero_cut.png")
        link.event("Détourage", "Héros détouré", asset)


def _alpha(hero: Image.Image, asset: Path, *providers: str) -> Image.Image:
    from rembg import new_session, remove
    return remove(hero, session=new_session(setting(asset, "CUTOUT_MODEL"), providers=list(providers)), only_mask=True)
