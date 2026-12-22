"""Étape 1c : le choix. La page montre les propositions ; on garde une image (hero.png) ou on redemande une série."""

from pathlib import Path

from PIL import Image

import link
from state import card, hero_ready, load_json, save_json, save_png, title
from steps import heroes, ideas


def done(asset: Path) -> bool:
    return hero_ready(asset)


def run(assets: list[Path]) -> None:
    while assets:
        again = [asset for asset in assets if not _choose(asset)]
        if again:
            ideas.run([a for a in again if not ideas.done(a)])
            heroes.run([a for a in again if not heroes.done(a)])
        assets = again


def _choose(asset: Path) -> bool:
    """False si une nouvelle série est demandée. Les images des séries précédentes restent proposées."""
    numbers = {int(path.stem) for path in (asset / "proposals").glob("*.png")}
    if not numbers:
        raise RuntimeError(f"{title(asset)} : Flow n'a rendu aucune image, relance l'étape pour réessayer.")
    while True:
        answer = link.ask("hero", asset)
        if answer.get("number") in numbers:
            keep(asset, answer["number"])
            return True
        if "subject" in answer:
            new_series(asset, answer["subject"])
            return False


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
