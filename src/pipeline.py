"""La pipeline : l'enchaînement des étapes, lancé par jobs.py dans un processus à part, pour un objet."""

import os
import select
import signal
import sys
import threading
import traceback
from multiprocessing.connection import Connection
from pathlib import Path

if __name__ == "__main__":  # pendant les imports, numba avalerait un « Arrêter » ; rien n'est encore à rendre : mourir tout de suite
    signal.signal(signal.SIGINT, signal.SIG_DFL)

import config
import link
from state import card, hero_ready, new_archive
from steps import clay, cutout, grid, heroes, ideas, pick, pick_views, rebuild, trellis, views

# Dans l'ordre, par étape de la page. Celles qui sont déjà faites sont sautées.
STEPS = [[ideas, heroes, pick, cutout], [trellis], [clay, views, pick_views, grid], [rebuild]]
# L'outil dont se sert chaque opération : config.PARALLEL limite le nombre d'objets sur chacun. Les choix suivent Flow, qui peut repeindre une vue.
TOOLS = {
    ideas: "Gemini", heroes: "Flow", pick: "Flow", cutout: "GPU local", trellis: "Colab",
    clay: "Blender", views: "Flow", pick_views: "Flow", grid: "Blender", rebuild: "Agent",
}
# Ce que produit chacune des quatre étapes de la page.
HERO = ("hero_cut.png", "hero.png")  # sans la galerie d'où il vient
PRODUCTS = [["ideas.json", "proposals", "images.json", "hero.png", "hero_cut.png", "request.json"], ["drive.json", "trellis"], ["views"], ["rebuild.tmp", "rebuild"]]


def prepare(asset: Path) -> None:
    """Fige la description, les références et les réglages du héros dans request.json, au premier départ."""
    if (asset / "request.json").is_file() or hero_ready(asset):
        return
    wanted = card(asset)
    if not wanted.get("description"):
        raise ValueError("Décris l'objet avant de démarrer.")
    pick.new_series(asset, wanted["description"], wanted["references"])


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
    set_aside(asset, first, also)


def set_aside(asset: Path, first: int, also: tuple[str, ...] = ()) -> None:
    """Les archive sans vérifier qu'ils pourraient être refaits : un fichier importé les remplace."""
    # La dernière étape d'abord : coupé en route, l'objet garde un début cohérent.
    names = [name for names in reversed(PRODUCTS[first:]) for name in names] + list(also)
    if found := [name for name in names if (asset / name).exists()]:
        archive = new_archive(asset)
        for name in found:
            (asset / name).rename(archive / name)


def steps_of(asset: Path) -> list[list]:
    """Un groupe de variantes ne fait que des images."""
    return [[ideas, heroes]] if card(asset).get("group") else STEPS


def current(asset: Path) -> int | None:
    """L'étape de la page à faire maintenant ; None si l'objet est terminé."""
    return next((n for n, steps in enumerate(steps_of(asset)) if not all(step.done(asset) for step in steps)), None)


def tool_of(step, asset: Path) -> str:
    """Le brut a deux outils possibles. Sur cette machine, c'est la carte du détourage : jamais les deux à la fois."""
    return "GPU local" if step is trellis and trellis.local(asset) else TOOLS[step]


def tool(asset: Path) -> str | None:
    """L'outil qu'il faut à l'objet maintenant ; None s'il est terminé."""
    return next((tool_of(step, asset) for steps in steps_of(asset) for step in steps if not step.done(asset)), None)


def run(asset: Path) -> None:
    """Tant que le même outil sert, ou jusqu'à une étape de la page dont Auto est coupé. link.Waiting : jusqu'à une question."""
    number, mine = current(asset), tool(asset)
    while number is not None:
        for step in steps_of(asset)[number]:
            if not step.done(asset):
                if tool_of(step, asset) != mine:
                    return link.relay() if tool(asset) != mine else None  # sinon l'étape d'avant n'a pas abouti, et elle a dit pourquoi
                link.step(step.__name__.removeprefix("steps."))
                step.run([asset])
                if step is heroes and hero_ready(asset):  # une série demandée en plus : la suite n'a pas été demandée
                    return link.pause()
        before, number = number, current(asset)
        if number == before:  # l'étape a dit pourquoi, et rien après elle n'est possible
            return
        if number is not None and not card(asset)["auto"][number]:  # relu maintenant : il a pu changer pendant l'étape d'avant
            return link.pause()


def _stop_with_server() -> None:
    """Serveur mort sans prévenir : s'arrêter aussi, sinon un second lancement travaillerait sur les mêmes objets."""
    select.select([os.pidfd_open(os.getppid())], [], [])
    os.killpg(0, signal.SIGINT)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)  # « Arrêter »
    link.channel = Connection(int(sys.argv[1]))
    threading.Thread(target=_stop_with_server, daemon=True).start()
    try:
        run(Path(sys.argv[2]))
    except link.Waiting:
        pass
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        traceback.print_exc()
        link.event("Pipeline", str(error), level="error")
        sys.exit(1)
