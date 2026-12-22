"""Étape 1c : le choix. La page montre les propositions ; `keep` garde une image (hero.png), `new_series` en redemande."""

from pathlib import Path

from PIL import Image

import link
from state import card, hero_ready, load_json, save_json, save_png


def done(asset: Path) -> bool:
    return hero_ready(asset)


def run(assets: list[Path]) -> None:
    for asset in assets:
        if not any((asset / "proposals").glob("*.png")):
            raise RuntimeError("Flow n'a rendu aucune image, relance l'étape pour réessayer.")
        link.ask("hero")


def keep(asset: Path, number: int) -> None:
    save_json(load_json(asset / "request.json") | {"chosen": number}, asset / "request.json")
    (asset / "hero_cut.png").unlink(missing_ok=True)  # détourage d'un héros précédent
    with Image.open(asset / "proposals" / f"{number:02d}.png") as image:
        save_png(image, asset / "hero.png")


def new_series(asset: Path, subject: str) -> None:
    request = load_json(asset / "request.json")
    request["series"] += 1
    request["references"] = [reference["file"] for reference in card(asset)["references"]]  # celles du moment
    request["subject"] = subject.strip() or request["subject"]
    request.pop("chosen", None)  # choix précédent, si le héros est à rechoisir
    save_json(request, asset / "request.json")
