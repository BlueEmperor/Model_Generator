"""Étape 1c : le choix. Une planche numérotée s'ouvre ; on garde une image (hero.png) ou on redemande une série."""

import json
from pathlib import Path

from PIL import Image

import board
from state import hero_ready, save_png
from steps import heroes, ideas

COLUMNS = 4  # de la planche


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
    images = {int(path.stem): path for path in sorted((asset / "proposals").glob("*.png"))}
    if not images:
        raise RuntimeError(f"{asset.name} : Flow n'a rendu aucune image, relance la pipeline pour réessayer.")
    titles = [idea["title"] for idea in json.loads((asset / "ideas.json").read_text())]
    tiles = [board.Tile(path, str(number), titles[number - 1]) for number, path in images.items()]
    board.show(asset / "board.png", [tiles[i:i + COLUMNS] for i in range(0, len(tiles), COLUMNS)])

    request = json.loads((asset / "request.json").read_text())
    print(f"\n{asset.name} — sujet : {request['subject']}")
    while True:
        answer = input("Numéro à garder, « r » pour une nouvelle série, « r nouveau sujet » pour changer aussi le sujet : ").strip()
        if answer.isdecimal() and int(answer) in images:
            request["chosen"] = int(answer)
            break
        command, _, subject = answer.partition(" ")
        if command.lower() == "r":
            request["series"] += 1
            request["subject"] = subject.strip() or request["subject"]
            request.pop("chosen", None)  # choix précédent, si hero.png a été supprimé pour rechoisir
            break
    (asset / "request.json").write_text(json.dumps(request, indent=2, ensure_ascii=False))
    if "chosen" not in request:
        return False
    (asset / "hero_cut.png").unlink(missing_ok=True)  # détourage d'un héros précédent
    with Image.open(images[request["chosen"]]) as image:
        save_png(image, asset / "hero.png")
    return True
