"""Lance toute la pipeline : uv run main.py"""

import json
import re
import shlex
import shutil
import unicodedata
from pathlib import Path

import config
from steps import clay, cutout, grid, heroes, ideas, pick, pick_views, rebuild, trellis, views

# Dans l'ordre. Chaque étape traite tous les objets d'un coup et saute ceux où elle est déjà faite.
STEPS = [ideas, heroes, pick, cutout, trellis, clay, views, pick_views, grid, rebuild]


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def ask_assets() -> list[Path]:
    answer = input("Objets à créer (séparés par des virgules ; vide = reprendre tous les objets existants) : ")
    subjects = {config.ASSETS_DIR / slugify(name): name.strip() for name in answer.split(",") if slugify(name)}
    if not subjects:
        return sorted(p for p in config.ASSETS_DIR.glob("*") if p.is_dir())
    # Un objet qui a déjà une demande ou un héros déposé à la main est simplement repris.
    new = {a: s for a, s in subjects.items() if not any((a / f).is_file() for f in ("request.json", "hero.png", "hero_cut.png"))}
    if new:
        ask_requests(new)
    return list(subjects)


def ask_requests(subjects: dict[Path, str]) -> None:
    """Les questions de lancement : écrit request.json et copie les références dans refs/."""
    references = {asset: ask_references(subject) for asset, subject in subjects.items()}
    proposals = ask_number("Propositions par objet", config.PROPOSALS, 8)
    print("Modèles d'image : " + ", ".join(f"{n} = {m}" for n, m in enumerate(config.IMAGE_MODELS, start=1)))
    model = config.IMAGE_MODELS[ask_number("Modèle", 1, len(config.IMAGE_MODELS)) - 1]
    for asset, subject in subjects.items():
        asset.mkdir(parents=True, exist_ok=True)
        for n, path in enumerate(references[asset], start=1):
            (asset / "refs").mkdir(exist_ok=True)
            shutil.copyfile(path, asset / "refs" / f"{n:02d}{path.suffix.lower()}")
        request = {"subject": subject, "proposals": proposals, "series": 1, "image_model": model}
        (asset / "request.json").write_text(json.dumps(request, indent=2, ensure_ascii=False))


def ask_references(subject: str) -> list[Path]:
    while True:
        answer = input(f"Images de référence pour « {subject} » (glisse les fichiers ici ; vide = aucune) : ")
        try:
            paths = [Path(p).expanduser() for p in shlex.split(answer)]
        except ValueError:  # guillemet non fermé
            paths = [Path(answer)]
        wrong = [str(p) for p in paths if not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")]
        if not wrong:
            return paths
        print(f"Pas une image PNG, JPG ou WebP : {', '.join(wrong)}")


def ask_number(question: str, default: int, maximum: int) -> int:
    while True:
        answer = input(f"{question} (1 à {maximum}, vide = {default}) : ").strip() or str(default)
        if answer.isdecimal() and 1 <= int(answer) <= maximum:
            return int(answer)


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
