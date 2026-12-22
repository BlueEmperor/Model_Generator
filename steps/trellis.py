"""Étape 2 : le brut 3D. Les héros détourés partent sur Drive, TRELLIS.2 tourne sur Colab, raw.glb revient."""

import json
import subprocess
import time
from pathlib import Path

import config
import link
from services import colab

DRIVE = f"{config.DRIVE_REMOTE}{config.DRIVE_ROOT}"


def done(asset: Path) -> bool:
    return raw_glb(asset) is not None


def raw_glb(asset: Path) -> Path | None:
    # trellis2_1024/, ou trellis2_512/ après un manque de mémoire
    return min(asset.glob("trellis/*/raw.glb"), default=None)


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if (a / "hero_cut.png").is_file()]
    for a in assets:
        if a not in ready:
            link.event("Colab", "hero_cut.png manquant, objet ignoré", a, "warning")
    if not config.HF_TOKEN_FILE.is_file():
        raise RuntimeError(f"Token Hugging Face absent ({config.HF_TOKEN_FILE}) : lance `hf auth login`.")

    for a in ready:
        _pull(a)  # résultats déjà sur Drive si la pipeline s'est arrêtée après Colab
    todo = [a for a in ready if not done(a)]
    if not todo:
        return

    for a in todo:
        _push(a)
    colab.run_notebook(
        config.COLAB_NOTEBOOK,
        uploads={config.HF_TOKEN_FILE: "/content/hf_cache/token"},  # fichier plutôt que --env, gardé en clair dans l'historique du CLI
        drive_check=f"/content/drive/MyDrive/{config.DRIVE_ROOT}/inbox",
        variables={"ONLY_ASSETS": [a.name for a in todo]},  # sinon le notebook traite aussi les vieux jobs d'inbox/
    )
    link.task(4)
    for a in todo:
        _pull(a)
        if done(a):
            link.event("Colab", "Brut téléchargé", a)
        else:
            link.event("Colab", "Pas de raw.glb, voir trellis/*/result.json", a, "error")


def _push(asset: Path) -> None:
    dest = f"{DRIVE}/inbox/{asset.name}"
    job = {"asset_slug": asset.name, "hero_image": "hero.png", "targets": {"trellis2": config.TRELLIS}}
    subprocess.run(["rclone", "copyto", str(asset / "hero_cut.png"), f"{dest}/hero.png"], check=True)
    subprocess.run(["rclone", "rcat", f"{dest}/job.json"], input=json.dumps(job, indent=2), text=True, check=True)


def _pull(asset: Path) -> None:
    # Échoue sans conséquence si le dossier n'existe pas encore sur Drive.
    subprocess.run(["rclone", "copy", f"{DRIVE}/outbox/{asset.name}", str(asset / "trellis")], capture_output=True)


def archive_remote(asset: Path) -> None:
    """Écarte le résultat gardé sur Drive : `_pull` le reprendrait, et le notebook ne referait pas l'objet."""
    source = f"{DRIVE}/outbox/{asset.name}"
    result = subprocess.run(["rclone", "lsf", source], capture_output=True, text=True)
    if result.returncode == 3:  # ce dossier n'existe pas
        return
    if result.returncode == 0:
        archive = f"{DRIVE}/archives/{asset.name}_{time.strftime('%Y%m%d_%H%M%S')}"
        result = subprocess.run(["rclone", "moveto", source, archive], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Drive inaccessible, rien n'a été changé : {result.stderr.strip()[-300:]}")
