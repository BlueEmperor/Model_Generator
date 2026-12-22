"""La pipeline : l'enchaînement des étapes, lancé par server.py dans un processus à part."""

import base64
import io
import os
import re
import select
import signal
import sys
import threading
import traceback
import unicodedata
from multiprocessing.connection import Connection
from pathlib import Path

from PIL import Image

import config
import link
from state import archive_slot, load_json, save_json
from steps import clay, cutout, grid, heroes, ideas, pick, pick_views, rebuild, trellis, views

# Dans l'ordre. Chaque étape traite tous les objets d'un coup et saute ceux où elle est déjà faite.
STEPS = [ideas, heroes, pick, cutout, trellis, clay, views, pick_views, grid, rebuild]
# Ce que produit chacune des quatre étapes de la page.
PRODUCTS = [["ideas.json", "proposals", "hero.png", "hero_cut.png"], ["trellis"], ["views"], ["rebuild.tmp", "rebuild"]]
REFERENCE_TYPES = {"PNG": "png", "JPEG": "jpg", "MPO": "jpg", "WEBP": "webp"}  # MPO : photo de téléphone, un JPEG qui en contient un second


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def create(objects: list[dict]) -> list[Path]:
    """Écrit request.json et refs/ pour chaque {"subject", "references": images en data URL}. Rien n'est écrit si une image est refusée."""
    new, assets = {}, []
    for wanted in objects:
        subject = wanted["subject"].strip()
        if not slugify(subject):
            raise ValueError(f"« {subject} » : il faut au moins une lettre ou un chiffre.")
        asset = config.ASSETS_DIR / slugify(subject)
        assets.append(asset)
        # Un objet qui a déjà une demande ou un héros déposé à la main est simplement repris.
        if not any((asset / f).is_file() for f in ("request.json", "hero.png", "hero_cut.png")):
            new[asset] = subject, [_reference(url) for url in wanted["references"]]
    if not assets:
        raise ValueError("Aucun objet à créer.")
    for asset in new:
        trellis.archive_remote(asset)  # le brut d'un ancien objet du même nom serait repris de Drive
    for asset, (subject, references) in new.items():
        asset.mkdir(parents=True, exist_ok=True)
        for n, (content, extension) in enumerate(references, start=1):
            (asset / "refs").mkdir(exist_ok=True)
            (asset / "refs" / f"{n:02d}.{extension}").write_bytes(content)
        save_json({"subject": subject, "proposals": config.PROPOSALS, "series": 1, "image_model": config.IMAGE_MODEL}, asset / "request.json")
    return list(dict.fromkeys(assets))


def _reference(url: str) -> tuple[bytes, str]:
    try:
        content = base64.b64decode(url.partition(",")[2])
        with Image.open(io.BytesIO(content)) as image:
            return content, REFERENCE_TYPES[image.format]
    except (OSError, KeyError, ValueError):
        raise ValueError("Une des références n'est pas une image PNG, JPG ou WebP.") from None


def reset(asset: Path, first: int, also: tuple[str, ...] = ()) -> None:
    """Prépare une nouvelle exécution à partir de l'étape `first` de la page : ses résultats et tout ce qui en dépend partent dans archives/."""
    if first == 0:
        request = load_json(asset / "request.json")
        if not request:
            raise ValueError("Ce héros a été déposé à la main : la pipeline ne saurait pas le refaire.")
    if first <= 1:
        trellis.archive_remote(asset)  # sinon l'ancien brut reviendrait de Drive
    archive = archive_slot(asset, "reprise")
    # La dernière étape d'abord : coupé en route, l'objet garde un début cohérent.
    for name in [name for names in reversed(PRODUCTS[first:]) for name in names] + list(also):
        if (asset / name).exists():
            archive.mkdir(exist_ok=True)
            (asset / name).rename(archive / name)
    if first == 0:
        archive.mkdir(exist_ok=True)
        save_json(request, archive / "request.json")
        request.pop("chosen", None)
        request.update(series=1, proposals=config.PROPOSALS, image_model=config.IMAGE_MODEL)
        save_json(request, asset / "request.json")


def run(assets: list[Path]) -> None:
    for step in STEPS:
        if todo := [a for a in assets if not step.done(a)]:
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
