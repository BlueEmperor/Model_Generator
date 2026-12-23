"""L'historique d'un objet : ce que garde chaque dossier archives/reprise_NN/, et comment le remettre en place."""

from contextlib import suppress
from pathlib import Path

import check
import pipeline
from state import basis, fingerprint, load_json, save_json
from steps import pick

PARTS = ("héros", "brut 3D", "jeu de vues")  # ce que state.basis identifie


def archives(asset: Path) -> list[Path]:
    """De la plus récente à la plus ancienne, sans celles dont il ne reste rien."""
    return sorted((path for path in asset.glob("archives/reprise_*") if held(path)), key=date, reverse=True)


def date(archive: Path) -> float:
    return load_json(archive / "origine.json").get("date") or archive.stat().st_mtime


def held(archive: Path) -> list[tuple[int, str]]:
    """Les résultats qu'elle contient, chacun avec son étape de la page, dans l'ordre."""
    return [(step, name) for step, names in enumerate(pipeline.PRODUCTS) for name in names if (archive / name).exists()]


def picture(archive: Path) -> Path | None:
    """L'image qui la résume : son résultat le plus avancé."""
    candidates = [*(path / "render_hero.png" for path in reversed(check.passes(archive))), archive / "views" / "front.png", archive / "views" / "clay_front.png", *(archive / name for name in pipeline.HERO)]
    return next((path for path in [*candidates, *sorted(archive.glob("proposals/[0-9]*.png"))] if path.is_file()), None)


def _hero_only(archive: Path) -> bool:
    """Un héros sans sa galerie : elle est restée dans l'objet (pipeline.HERO)."""
    return held(archive)[0][0] == 0 and not (archive / "request.json").is_file()


def blocker(asset: Path, archive: Path) -> str | None:
    """Pourquoi elle ne peut pas être restaurée : ses résultats se retrouveraient avec un héros, un brut ou des vues dont ils ne viennent pas."""
    first, origin = held(archive)[0][0], load_json(archive / "origine.json")
    if first == 0 and not _hero_only(archive):
        return None  # elle contient tout depuis le début
    if "basis" not in origin:
        return "Elle date d'une version qui ne notait pas de quel héros, de quel brut ni de quelles vues elle venait."
    if _hero_only(archive):
        if not any((archive / name).is_file() for name in pipeline.HERO):
            return "Elle est incomplète."
        same = origin["proposal"] == fingerprint(list(asset.glob(f"proposals/{origin['chosen'] or 0:02d}.png")))
        return None if same else "L'image de son héros n'est plus dans la galerie."
    now = basis(asset)
    wrong = next((n for n in range(first) if origin["basis"][n] != now[n]), None)
    if wrong is None:
        return None
    source = next((other for other in archives(asset) if any(step == wrong for step, _ in held(other)) and load_json(other / "origine.json").get("basis", [None] * 3)[wrong] == origin["basis"][wrong]), None)
    return f"Elle vient d'un autre {PARTS[wrong]}." + (f" Restaure d'abord la reprise {source.name.rpartition('_')[2]}." if source else "")


def restore(asset: Path, name: str) -> dict:
    """Remet cette reprise en place, après avoir archivé ce qu'elle remplace. Rend les réglages qui avaient servi. Rien ne doit calculer.

    Coupée en route, elle se termine en la demandant à nouveau.
    """
    archive = next((path for path in archives(asset) if path.name == name), None)
    if not archive:
        raise ValueError("Cette reprise n'existe plus.")
    if reason := blocker(asset, archive):
        raise ValueError(reason)
    found, origin, hero_only = held(archive), load_json(archive / "origine.json"), _hero_only(archive)
    if not origin.get("started") or any((asset / name).exists() for _, name in found):
        first = 1 if hero_only else found[0][0]
        pipeline.set_aside(asset, first, also=pipeline.HERO if hero_only else ())
        save_json(origin | {"started": True}, archive / "origine.json")
    if hero_only and (asset / "request.json").is_file():
        pick.note(asset, origin["chosen"])
    for _, product in found:  # la première étape d'abord : coupé en route, l'objet garde un début cohérent
        (archive / product).rename(asset / product)
    used = load_json(archive / "reglages.json")
    for name in ("reglages.json", "origine.json"):
        (archive / name).unlink(missing_ok=True)
    with suppress(OSError):  # un fichier ajouté à la main reste
        archive.rmdir()
    return used
