"""Étape 2 : le brut 3D. TRELLIS.2 ou Pixal3D tourne sur cette machine, ou TRELLIS.2 sur Colab : le héros détouré part alors sur Drive, et raw.glb en revient."""

import hashlib
import json
import secrets
import shutil
import struct
import subprocess
import time
from itertools import groupby
from pathlib import Path

import config
import link
from services import colab, trellis_local
from state import load_json, save_json, setting

DRIVE = f"{config.DRIVE_REMOTE}{config.DRIVE_ROOT}"


def done(asset: Path) -> bool:
    return raw_glb(asset) is not None


def local(asset: Path) -> bool:
    return setting(asset, "TRELLIS_ON") == "local"


def raw_glb(asset: Path) -> Path | None:
    # local/, trellis2_1024/, trellis2_512/ après un manque de mémoire, ou import/
    return min(asset.glob("trellis/*/raw.glb"), default=None)


def check_import(content: bytes) -> None:
    """ValueError si ce n'est pas un GLB complet, qui se suffit à lui-même et contient un modèle."""
    try:
        magic, version, size, length, kind = struct.unpack_from("<4sIII4s", content)
        if (magic, version, size, kind) != (b"glTF", 2, len(content), b"JSON"):
            raise ValueError
        model = json.loads(content[20:20 + length])
        outside = [one["uri"] for one in model.get("buffers", []) + model.get("images", []) if not one.get("uri", "data:").startswith("data:")]
    except (struct.error, ValueError, AttributeError, TypeError):
        raise ValueError("Ce fichier n'est pas un GLB lisible, ou il est incomplet.") from None
    if outside:
        raise ValueError(f"Ce GLB dépend d'un autre fichier, « {outside[0]} ». Exporte-le avec tout dedans.")
    if not model.get("meshes"):
        raise ValueError("Ce GLB ne contient aucun modèle.")


def save_import(asset: Path, name: str, content: bytes) -> None:
    """Ce GLB tient lieu de brut. L'ancien doit déjà être archivé."""
    partial = asset / "trellis.tmp"
    shutil.rmtree(partial, ignore_errors=True)
    (partial / "import").mkdir(parents=True)
    (partial / "import" / "raw.glb").write_bytes(content)
    save_json({"imported": name}, partial / "import" / "result.json")
    partial.rename(asset / "trellis")


def run(assets: list[Path]) -> None:
    ready = [a for a in assets if (a / "hero_cut.png").is_file()]
    for a in assets:
        if a not in ready:
            link.event("TRELLIS.2", "hero_cut.png manquant, objet ignoré", a, "warning")
    for a in ready:
        if local(a):
            _compute_here(a)
    if away := [a for a in ready if not local(a)]:
        _run_on_colab(away)


def _compute_here(asset: Path) -> None:
    (asset / "trellis").mkdir(exist_ok=True)  # vide : le calcul a commencé (snapshot.py)
    partial, start = asset / "trellis.tmp", time.monotonic()
    quality, model = setting(asset, "TRELLIS")["pipeline_type"], setting(asset, "RAW_MODEL")
    shutil.rmtree(partial, ignore_errors=True)
    (partial / "local").mkdir(parents=True)
    link.event("GPU local", f"{model} calcule sur cette machine, 4 à 10 min d'habitude", asset)
    try:
        about = trellis_local.generate(asset / "hero_cut.png", partial / "raw.glb", quality, model)
        (partial / "raw.glb").rename(partial / "local" / "raw.glb")
        save_json({
            "asset_slug": asset.name, "status": "ok", "gpu_name": "cette machine", "seed": config.TRELLIS_SEED,
            "pipeline_type": quality, **about, "duration_s": round(time.monotonic() - start, 1),
        }, partial / "local" / "result.json")
        (partial / "local").rename(asset / "trellis" / "local")
    finally:
        shutil.rmtree(partial, ignore_errors=True)  # le maillage complet pèse jusqu'à 700 Mo
    link.event("GPU local", "Brut calculé", asset)


def _run_on_colab(ready: list[Path]) -> None:
    if not config.HF_TOKEN_FILE.is_file():
        raise RuntimeError(f"Token Hugging Face absent ({config.HF_TOKEN_FILE}) : lance `hf auth login`.")

    keys = {a: _key(a) for a in ready}
    for a in ready:
        _pull(a, keys[a])  # résultats déjà sur Drive si la pipeline s'est arrêtée après Colab
    todo = [a for a in ready if not done(a)]
    # Une session Colab par ordre de préférence des GPU : il vaut pour toute la session.
    for gpus, group in groupby(sorted(todo, key=_gpus), key=_gpus):
        _compute(list(group), keys, gpus)


def _gpus(asset: Path) -> list[str]:
    return setting(asset, "COLAB_GPUS")


def _compute(assets: list[Path], keys: dict[Path, str], gpus: list[str]) -> None:
    link.task(0)
    for a in assets:
        _push(a, keys[a])
    colab.run_notebook(
        config.COLAB_NOTEBOOK,
        uploads={config.HF_TOKEN_FILE: "/content/hf_cache/token"},  # fichier plutôt que --env, gardé en clair dans l'historique du CLI
        drive_check=f"/content/drive/MyDrive/{config.DRIVE_ROOT}/inbox",
        variables={"ONLY_ASSETS": [keys[a] for a in assets]},  # sinon le notebook traite aussi les vieux jobs d'inbox/
        gpus=gpus,
    )
    link.task(4)
    for a in assets:
        _pull(a, keys[a])
        if done(a):
            link.event("Colab", "Brut téléchargé", a)
        else:
            link.event("Colab", "Pas de raw.glb, voir trellis/*/result.json", a, "error")


def _key(asset: Path) -> str:
    """Le nom de ce calcul sur Drive, gardé dans drive.json. Un autre héros ou d'autres réglages en donnent un nouveau :

    le résultat d'un ancien calcul, même rendu en retard, ne peut plus être pris pour le bon.
    """
    wanted = {"hero": hashlib.sha256((asset / "hero_cut.png").read_bytes()).hexdigest(), "settings": setting(asset, "TRELLIS")}
    saved = load_json(asset / "drive.json")
    if not saved.get("key", "").startswith(f"{asset.name}-"):  # dossier copié : cette clé reste à l'original
        saved = {}
    if wanted.items() <= saved.items():
        return saved["key"]
    former = saved.get("former", []) + ([saved["key"]] if saved else [])  # pour savoir un jour quoi nettoyer sur Drive
    key = f"{asset.name}-{secrets.token_hex(4)}"
    save_json({"key": key, **wanted, "former": former}, asset / "drive.json")
    return key


def _push(asset: Path, key: str) -> None:
    dest = f"{DRIVE}/inbox/{key}"
    job = {"asset_slug": key, "hero_image": "hero.png", "targets": {"trellis2": load_json(asset / "drive.json")["settings"]}}
    subprocess.run(["rclone", "copyto", str(asset / "hero_cut.png"), f"{dest}/hero.png"], check=True)
    subprocess.run(["rclone", "rcat", f"{dest}/job.json"], input=json.dumps(job, indent=2), text=True, check=True)


def _pull(asset: Path, key: str) -> None:
    """Reprend le résultat s'il est complet. Le notebook écrit result.json en dernier."""
    partial = asset / "trellis.tmp"
    shutil.rmtree(partial, ignore_errors=True)
    # Échoue sans conséquence si le dossier n'existe pas encore sur Drive.
    subprocess.run(["rclone", "copy", f"{DRIVE}/outbox/{key}", str(partial)], capture_output=True)
    for variant in partial.glob("*/"):
        result = load_json(variant / "result.json")
        if (result.get("asset_slug"), result.get("status")) != (key, "ok"):
            (variant / "raw.glb").unlink(missing_ok=True)
        (asset / "trellis").mkdir(exist_ok=True)
        shutil.rmtree(asset / "trellis" / variant.name, ignore_errors=True)
        variant.rename(asset / "trellis" / variant.name)
    shutil.rmtree(partial, ignore_errors=True)
