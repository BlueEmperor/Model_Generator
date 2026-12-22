"""La pipeline : l'enchaînement des étapes, lancé par server.py dans un processus à part."""

import os
import select
import signal
import sys
import threading
import traceback
from multiprocessing.connection import Connection
from pathlib import Path

import config
import link
from state import archive_slot, card, hero_ready, save_json, setting
from steps import clay, cutout, grid, heroes, ideas, pick, pick_views, rebuild, trellis, views

# Dans l'ordre, par étape de la page. Chacune traite tous les objets d'un coup et saute ceux où elle est déjà faite.
STEPS = [[ideas, heroes, pick, cutout], [trellis], [clay, views, pick_views, grid], [rebuild]]
# Ce que produit chacune des quatre étapes de la page.
PRODUCTS = [["ideas.json", "proposals", "hero.png", "hero_cut.png", "request.json"], ["drive.json", "trellis"], ["views"], ["rebuild.tmp", "rebuild"]]


def prepare(asset: Path) -> None:
    """Fige la description, les références et les réglages du héros dans request.json, au premier départ."""
    if (asset / "request.json").is_file() or hero_ready(asset):
        return
    wanted = card(asset)
    if not wanted.get("description"):
        raise ValueError("Décris l'objet avant de démarrer.")
    save_json({
        "subject": wanted["description"], "references": [reference["file"] for reference in wanted["references"]],
        "proposals": setting(asset, "PROPOSALS"), "series": 1, "image_model": setting(asset, "IMAGE_MODEL"),
    }, asset / "request.json")


def check_reset(asset: Path, first: int) -> None:
    """ValueError si `reset` à cette étape laisserait un objet impossible à relancer."""
    asked = (asset / "request.json").is_file()
    if first == 0 and hero_ready(asset) and not asked:
        raise ValueError("Ce héros a été déposé à la main : la pipeline ne saurait pas le refaire.")
    if not card(asset).get("description") and (first == 0 or not (asked or hero_ready(asset))):
        raise ValueError("Décris l'objet avant de recommencer.")


def reset(asset: Path, first: int, also: tuple[str, ...] = ()) -> None:
    """Prépare une nouvelle exécution à partir de l'étape `first` de la page : ses résultats et tout ce qui en dépend partent dans archives/."""
    check_reset(asset, first)
    archive = archive_slot(asset, "reprise")
    # La dernière étape d'abord : coupé en route, l'objet garde un début cohérent.
    for name in [name for names in reversed(PRODUCTS[first:]) for name in names] + list(also):
        if (asset / name).exists():
            archive.mkdir(exist_ok=True)
            (asset / name).rename(archive / name)
    if archive.exists():
        save_json(card(asset).get("used", {}), archive / "reglages.json")  # avec quoi ces résultats ont été faits


def current(asset: Path) -> int | None:
    """L'étape de la page à faire maintenant ; None si l'objet est terminé."""
    return next((n for n, steps in enumerate(STEPS) if not all(step.done(asset) for step in steps)), None)


def run(assets: list[Path]) -> None:
    """Jusqu'au bout, ou jusqu'à la prochaine étape de la page dont Auto est coupé."""
    asked = {asset: current(asset) for asset in assets}  # celle-ci, l'utilisateur vient de la demander
    for number, steps in enumerate(STEPS):
        here = []  # sans les objets en échec, restés à une étape d'avant
        for asset in [a for a in assets if current(a) == number]:
            if number == asked[asset] or card(asset)["auto"][number]:  # relu maintenant : il a pu changer pendant l'étape d'avant
                here.append(asset)
            else:
                link.pause(asset)
        for step in steps:
            if todo := [a for a in here if not step.done(a)]:
                link.step(step.__name__.removeprefix("steps."), todo)
                step.run(todo)


def _stop_with_server() -> None:
    """Serveur mort sans prévenir : s'arrêter aussi, sinon un second lancement travaillerait sur les mêmes objets."""
    select.select([os.pidfd_open(os.getppid())], [], [])
    os.killpg(0, signal.SIGINT)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)  # « Arrêter » ; ignoré par défaut si le serveur tourne en arrière-plan
    link.channel = Connection(int(sys.argv[1]))
    threading.Thread(target=_stop_with_server, daemon=True).start()
    try:
        run([Path(path) for path in sys.argv[2:]])
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        traceback.print_exc()
        link.event("Pipeline", str(error), level="error")
        sys.exit(1)
