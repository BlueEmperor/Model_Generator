"""Lance toute la pipeline : python3 main.py"""

import re
import unicodedata

import config
from steps import trellis

# Dans l'ordre. Chaque étape traite tous les objets d'un coup et saute ceux où elle est déjà faite.
STEPS = [trellis]


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def ask_assets() -> list:
    answer = input("Objets à créer (séparés par des virgules ; vide = reprendre tous les objets existants) : ")
    slugs = [slugify(name) for name in answer.split(",") if slugify(name)]
    for slug in slugs:
        (config.ASSETS_DIR / slug).mkdir(parents=True, exist_ok=True)
    if slugs:
        return [config.ASSETS_DIR / slug for slug in slugs]
    return sorted(p for p in config.ASSETS_DIR.glob("*") if p.is_dir())


def main() -> None:
    assets = ask_assets()
    if not assets:
        print("Aucun objet.")
        return
    for step in STEPS:
        name = step.__name__.removeprefix("steps.")
        todo = [a for a in assets if not step.done(a)]
        print(f"\n=== {name} : {len(todo)} objet(s) à traiter ===")
        if todo:
            step.run(todo)


if __name__ == "__main__":
    main()
