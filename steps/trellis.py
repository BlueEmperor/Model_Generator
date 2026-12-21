"""Étape 2 : le brut 3D. Les héros détourés partent sur Drive, TRELLIS.2 tourne sur Colab, raw.glb revient."""

import json
import subprocess
from pathlib import Path

import config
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
            print(f"[TRELLIS] {a.name} : hero_cut.png manquant, objet ignoré.")
    if not config.HF_TOKEN_FILE.is_file():
        raise SystemExit(f"[TRELLIS] Token Hugging Face absent ({config.HF_TOKEN_FILE}) : lance `hf auth login`.")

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
    for a in todo:
        _pull(a)
        if not done(a):
            print(f"[TRELLIS] {a.name} : pas de raw.glb, voir {a / 'trellis'}/*/result.json")


def _push(asset: Path) -> None:
    dest = f"{DRIVE}/inbox/{asset.name}"
    job = {"asset_slug": asset.name, "hero_image": "hero.png", "targets": {"trellis2": config.TRELLIS}}
    subprocess.run(["rclone", "copyto", str(asset / "hero_cut.png"), f"{dest}/hero.png"], check=True)
    subprocess.run(["rclone", "rcat", f"{dest}/job.json"], input=json.dumps(job, indent=2), text=True, check=True)


def _pull(asset: Path) -> None:
    # Échoue sans conséquence si le dossier n'existe pas encore sur Drive.
    subprocess.run(["rclone", "copy", f"{DRIVE}/outbox/{asset.name}", str(asset / "trellis")], capture_output=True)
