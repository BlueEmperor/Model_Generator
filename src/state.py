"""L'état d'un objet = les fichiers de son dossier : un fichier présent doit donc toujours être complet et à jour."""

import hashlib
import json
import re
import time
from pathlib import Path

from PIL import Image

import config


def hero_ready(asset: Path) -> bool:
    """Héros choisi, ou déposé à la main (pas de request.json) : plus rien à inventer, dessiner ou choisir. Un groupe n'en a jamais besoin."""
    by_hand = not (asset / "request.json").is_file() and (asset / "hero_cut.png").is_file()
    return (asset / "hero.png").is_file() or by_hand or card(asset).get("group", False)


def series(asset: Path) -> list[dict]:
    """Les séries d'images demandées, dans l'ordre. `first` : le numéro de la première image de chacune."""
    request = load_json(asset / "request.json")
    if isinstance(every := request.get("series", []), list):
        return every
    # Avant le 2026-12-23, seule la dernière demande était gardée, et toutes avaient le même nombre d'images.
    count = request["proposals"]
    # Encore avant, elle n'avait pas de liste : toutes les images de refs/ comptent.
    files = request["references"] if "references" in request else sorted(path.name for path in (asset / "refs").glob("*"))
    last = {"subject": request["subject"], "references": [{"name": file, "file": file} for file in files]}
    return [
        {"mode": "ideas", "image_model": request["image_model"], "proposals": count, "first": count * n + 1}
        | (last if n == every - 1 else {"subject": None, "references": []})
        for n in range(every)
    ]


def pending(asset: Path) -> dict | None:
    """La série à dessiner. Une fois le héros choisi, seulement une série demandée en plus (`extra`)."""
    every = series(asset)
    return every[-1] if every and (every[-1].get("extra") or not hero_ready(asset)) else None


def origin(asset: Path) -> dict:
    """La série du héros choisi, sinon la dernière ; vide si le héros a été déposé à la main."""
    every, chosen = series(asset), load_json(asset / "request.json").get("chosen")
    return next((one for one in reversed(every) if not chosen or one["first"] <= chosen), {})


def card(asset: Path) -> dict:
    """La fiche de l'objet, objet.json : titre, description, réglages... Écrite par projects.py seulement."""
    return load_json(asset / "objet.json")


def title(asset: Path) -> str:
    return card(asset).get("title") or asset.name.replace("_", " ")


def setting(asset: Path, name: str):
    """La valeur de config.py, ou celle que l'objet a en propre."""
    # Un objet d'avant ces réglages garde son comportement, quelles que soient les dernières valeurs utilisées.
    return ({"PROMPT_MODE": "ideas"} | card(asset).get("settings", {})).get(name, getattr(config, name))


def file_name(text: str) -> str:
    """Un titre utilisable comme nom de fichier, sur n'importe quel disque."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "-", text)[:60].strip(". ") or "Sans titre"


def save_png(image: Image.Image, path: Path) -> None:
    """Le fichier n'apparaît qu'une fois complet, même si la pipeline est coupée pendant l'écriture."""
    partial = path.with_suffix(".tmp")
    image.save(partial, "PNG")
    partial.replace(path)


def save_json(content: object, path: Path) -> None:
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(content, indent=2, ensure_ascii=False))
    partial.replace(path)


def load_json(path: Path) -> dict:
    """Vide si le fichier n'existe pas."""
    return json.loads(path.read_text()) if path.is_file() else {}


# Ce qui identifie le résultat des trois premières étapes de la page : la suite ne va qu'avec celui dont elle vient.
RESULTS = [("hero_cut.png",), ("trellis/*/raw.glb",), ("views/cameras.json", "views/*.png")]


def basis(asset: Path) -> list[str | None]:
    """L'empreinte de chacun de ces résultats ; None s'il manque."""
    return [fingerprint(sorted(path for pattern in patterns for path in asset.glob(pattern) if path.is_file())) for patterns in RESULTS]


def fingerprint(files: list[Path]) -> str | None:
    whole = hashlib.sha256()
    for path in files:
        with path.open("rb") as file:
            whole.update(hashlib.file_digest(file, "sha256").digest())
    return whole.hexdigest() if files else None


def new_archive(asset: Path) -> Path:
    """Un dossier archives/reprise_NN/, avec de quoi savoir d'où vient ce qu'on va y déplacer (history.py) : l'appeler avant.

    L'agent de reconstruction ne voit pas archives/.
    """
    n = 1
    while (archive := asset / "archives" / f"reprise_{n:02d}").exists():
        n += 1
    archive.mkdir(parents=True)
    save_json(card(asset).get("used", {}), archive / "reglages.json")  # avec quoi ces résultats ont été faits
    chosen = load_json(asset / "request.json").get("chosen")
    save_json({
        "date": time.time(), "basis": basis(asset),
        "chosen": chosen, "proposal": fingerprint(list(asset.glob(f"proposals/{chosen or 0:02d}.png"))),
    }, archive / "origine.json")
    return archive
