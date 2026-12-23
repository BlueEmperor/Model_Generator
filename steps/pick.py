"""Étape 1c : le choix. La page montre les propositions ; `keep` garde une image (hero.png), `new_series` en redemande."""

import shutil
from pathlib import Path

from PIL import Image

import link
from state import hero_ready, load_json, save_json, save_png, series, setting


def done(asset: Path) -> bool:
    return hero_ready(asset)


def run(assets: list[Path]) -> None:
    link.ask("hero")


def keep(asset: Path, number: int) -> None:
    save_json({"series": _settled(asset), "chosen": number}, asset / "request.json")
    (asset / "hero_cut.png").unlink(missing_ok=True)  # détourage d'un héros précédent
    with Image.open(asset / "proposals" / f"{number:02d}.png") as image:
        save_png(image, asset / "hero.png")


def take(source: Path, number: int, copy: Path) -> None:
    """Le début d'une variante : une image de `source` et la demande qui l'a produite, gardée comme héros."""
    (copy / "proposals").mkdir()
    shutil.copy2(source / "proposals" / f"{number:02d}.png", copy / "proposals")
    asked = next(one for one in reversed(_settled(source)) if one["first"] <= number)
    save_json({"series": [asked]}, copy / "request.json")
    keep(copy, number)


def new_series(asset: Path, subject: str, references: list[dict]) -> None:
    """Demande une série avec les réglages du moment. Un héros déjà choisi le reste, et la suite n'est pas touchée."""
    every, chosen = _settled(asset), load_json(asset / "request.json").get("chosen")
    asked = {
        "mode": setting(asset, "PROMPT_MODE"), "subject": subject, "references": references,
        "image_model": setting(asset, "IMAGE_MODEL"), "proposals": setting(asset, "PROPOSALS"),
        "first": every[-1]["first"] + every[-1]["proposals"] if every else 1,
    }
    extra = hero_ready(asset)
    save_json({"series": [*every, asked | ({"extra": True} if extra else {})]} | ({"chosen": chosen} if extra else {}), asset / "request.json")


def abandon(asset: Path) -> None:
    """N'attend plus la série demandée en plus. Les images déjà reçues restent."""
    save_json(load_json(asset / "request.json") | {"series": _settled(asset)}, asset / "request.json")


def forget(asset: Path) -> None:
    """Plus aucun héros choisi : il ne reste que la galerie."""
    save_json({"series": _settled(asset)}, asset / "request.json")


def _settled(asset: Path) -> list[dict]:
    return [{key: value for key, value in one.items() if key != "extra"} for one in series(asset)]
