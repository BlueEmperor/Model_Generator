"""Ce que la page affiche, lu dans les dossiers des objets et dans le travail en cours. Même forme que interface/data.js."""

import re
from functools import lru_cache
from itertools import takewhile
from pathlib import Path
from urllib.parse import quote

import check
import config
import settings
from state import hero_ready, load_json
from steps import clay, cutout, grid, heroes, ideas, pick, pick_views, rebuild, trellis, views

# Les quatre étapes de la page : nom, tâches, étapes de la pipeline.
STEPS = [
    ("Héros 2D", ["Idées", "Images Flow", "Choix du héros", "Détourage"], [ideas, heroes, pick, cutout]),
    ("Brut 3D", ["Envoi du héros", "GPU Colab", "Accès à Drive", "TRELLIS.2", "Récupération du GLB"], [trellis]),
    ("Vues de détail", ["Rendus argile", "Avant de l’objet", "Peinture Flow", "Choix des vues", "Grilles"], [clay, views, pick_views, grid]),
    ("Reconstruction", ["Première passe", "Première critique", "Seconde critique", "Rapport de l’agent", "Contrôle final"], [rebuild]),
]


def assets() -> list[Path]:
    """Le plus récent d'abord."""
    if not config.ASSETS_DIR.is_dir():
        return []
    return sorted((p for p in config.ASSETS_DIR.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)


def snapshot(slug: str, job) -> dict:
    """`slug` : l'objet affiché ; inconnu ou vide, celui du travail en cours, sinon le plus récent."""
    everything = assets()
    asset = next((a for a in everything if a.name == slug), None) or next((a for a in everything if a in job.assets), everything[0] if everything else None)
    data = {
        "assets": [{"slug": a.name, "name": _name(a), "status": _live_status(a, job)} for a in everything],
        "asset": None, "steps": [], "busy": job.running, "events": list(job.events), "settings": settings.read(),
        "agents": {label: config.AGENT_MODELS[key] for key, label in settings.AGENTS.items()},
    }
    if not asset:
        return data
    request, result = load_json(asset / "request.json"), _result(asset)
    pictures = media(asset)
    passes = _passes(asset)
    critiques = [(n, asset / "rebuild" / f"critique_{n}.md") for n in (1, 2)]
    report = asset / "rebuild" / "report.md"
    return data | {
        "asset": {"slug": asset.name, "name": _name(asset)},
        "question": job.question if job.asks(asset) else None,
        "media": {name: f"files/{quote(asset.name)}/{name}?{path.stat().st_mtime_ns}" for name, path in pictures.items()},
        "run": {
            "hero": request.get("chosen") if hero_ready(asset) else None,
            "imageModel": request.get("image_model"),
            "agent": settings.AGENTS[config.AGENT],
            "pass": len(passes),
            "model": rebuild.done(asset),
            "gpu": result.get("gpu_name", "").removeprefix("NVIDIA ") or None,
            "started": job.started if asset in job.assets else None,
            "ended": job.ended if asset in job.assets else None,
        },
        "steps": _steps(asset, job, passes),
        "heroes": _heroes(asset),
        "views": _views(asset, job, pictures),
        "passes": passes,
        "critiques": [_critique(n, path) for n, path in critiques if path.is_file()],
        "report": report.read_text() if report.is_file() else None,
    }


def media(asset: Path) -> dict[str, Path]:
    """Les images d'un objet, sous le nom que la page leur donne."""
    folder, passes = asset / "views", check.passes(asset)
    found = {f"p{int(path.stem)}": path for path in (asset / "proposals").glob("[0-9]*.png")}
    found["hero"] = next((asset / f for f in ("hero_cut.png", "hero.png") if (asset / f).is_file()), asset / "hero.png")
    found["raw"] = passes[-1] / "raw_hero.png" if passes else folder / "clay_front.png"  # en couleur dès la première passe
    for view in pick_views.VIEWS:
        found |= {view: folder / f"{view}.png", f"clay_{view}": folder / f"clay_{view}.png", f"grid{view}": folder / "grid" / f"{view}.png"}
        found |= {path.stem: path for path in views.attempts(asset, view)}
    for path in passes:
        found[f"r{int(path.name)}"] = path / "render_hero.png"
        found["sheet"] = path / "sheet_hero.png"
    return {name: path for name, path in found.items() if path.is_file()}


def _name(asset: Path) -> str:
    subject = load_json(asset / "request.json").get("subject") or asset.name.replace("_", " ")
    return subject[:1].upper() + subject[1:]


def _result(asset: Path) -> dict:
    raw = trellis.raw_glb(asset)
    return load_json(raw.with_name("result.json")) if raw else {}


def _live_status(asset: Path, job) -> str:
    if all(module.done(asset) for _, _, modules in STEPS for module in modules):
        return "done"
    if asset in job.assets and asset.name in job.failed:
        return "error"
    if job.running and asset in job.assets:
        return "waiting" if job.asks(asset) else "running"
    return "error" if asset in job.assets and not job.stopped else "stopped"


def _steps(asset: Path, job, passes: list[dict]) -> list[dict]:
    steps, live = [], _live_status(asset, job)
    for number, (name, tasks, modules) in enumerate(STEPS):
        finished = len(list(takewhile(lambda module: module.done(asset), modules)))
        step = {"name": name, "tasks": tasks, "time": "", "summary": _summary(number, asset, passes)}
        if finished == len(modules):
            step |= {"status": "done", "finished": len(tasks), "badge": step["summary"]}
            if number == 1 and (seconds := _result(asset).get("duration_s")):
                step["time"] = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
        elif any(s["status"] != "done" for s in steps):
            step |= {"status": "todo", "finished": 0}
        else:
            step |= {"status": live, "finished": _finished(number, finished, asset, job, passes)}
            if live == "waiting":
                step["question"] = job.question["name"]
            elif live == "running":
                step["summary"] = _latest(asset, job) if asset in job.working else "Attend la fin de l’étape pour les autres objets"
            elif live == "error":
                step["message"] = _latest(asset, job, serious=True)
        steps.append(step)
    return steps


def _finished(number: int, modules: int, asset: Path, job, passes: list[dict]) -> int:
    """Le nombre de tâches faites, dans une étape qui n'est pas terminée."""
    if number == 1:
        return job.task if asset in job.working and job.step == "trellis" else 0
    if number == 2:  # l'argile compte deux tâches : le rendu, puis l'avant
        return modules + 1 if modules else int(job.asks(asset))
    if number == 3:
        folder = asset / "rebuild"
        files = [(folder / name).is_file() for name in ("critique_1.md", "critique_2.md", "report.md")]
        return len(list(takewhile(bool, [bool(passes), *files])))
    return modules


def _summary(number: int, asset: Path, passes: list[dict]) -> str:
    if number == 0:
        count = len(list((asset / "proposals").glob("[0-9]*.png")))
        return f"{count} proposition{'s' if count > 1 else ''}" if count else "Héros déposé à la main" if not (asset / "request.json").is_file() else ""
    if number == 1:
        faces = _result(asset).get("face_count")
        return f"TRELLIS.2 · {faces:,} faces".replace(",", " ") if faces else "TRELLIS.2"
    if number == 2:
        count = sum((asset / "views" / f"{view}.png").is_file() for view in pick_views.VIEWS)
        return f"{count} vue{'s' if count > 1 else ''} sur {len(pick_views.VIEWS)}"
    return f"Passe {len(passes):03d}" if passes else "Aucune passe"


def _latest(asset: Path, job, serious: bool = False) -> str:
    """Le dernier événement qui concerne l'objet ; `serious` : la dernière erreur, sinon le dernier avertissement."""
    mine = [event for event in job.events if event["run"] == job.run and event["asset"] in (None, asset.name)]
    if serious:
        mine = [e for e in mine if e["level"] == "error"] or [e for e in mine if e["level"]]
        return mine[0]["text"] if mine else "L’étape n’est pas allée au bout, sans dire pourquoi. Le terminal en dit peut-être plus."
    return mine[0]["text"] if mine else "Démarrage"


def _heroes(asset: Path) -> list[dict]:
    titles = [idea["title"] for idea in load_json(asset / "ideas.json") or []]
    numbers = sorted(int(path.stem) for path in (asset / "proposals").glob("[0-9]*.png"))  # Flow peut en oublier
    return [{"number": n, "name": titles[n - 1] if n <= len(titles) else ""} for n in numbers]


def _views(asset: Path, job, pictures: dict[str, Path]) -> list[dict]:
    kept = job.question.get("kept", {}) if job.asks(asset) else {}
    result = []
    for view in pick_views.VIEWS:
        attempts = [{"image": path.stem, "score": _score(asset / "views" / f"clay_{view}.png", path)} for path in views.attempts(asset, view)]
        latest = attempts[-1]["image"] if attempts else None
        result.append({"id": view, "image": view if view in pictures else latest, "kept": kept.get(view, len(attempts) - 1), "attempts": attempts})
    return result


def _score(clay_file: Path, painted_file: Path) -> float:
    return _cached_score(clay_file, clay_file.stat().st_mtime_ns, painted_file, painted_file.stat().st_mtime_ns)


@lru_cache(maxsize=1000)
def _cached_score(clay_file: Path, _clay_time: int, painted_file: Path, _painted_time: int) -> float:
    return round(float(pick_views.silhouette_iou(clay_file, painted_file)), 3)


def _passes(asset: Path) -> list[dict]:
    measures = [load_json(path / "measures.json") for path in check.passes(asset)]
    return [{"score": m["silhouettes"]["hero"] * 100, "triangles": m["triangles"], "open": len(m["pieces_non_etanches"])} for m in measures]


def _critique(number: int, path: Path) -> dict:
    text = path.read_text()
    judged = re.search(r"passe (\d+)", text.partition("\n")[0])  # son titre ; None si l'agent ne l'y a pas mis
    return {"number": number, "pass": int(judged[1]) if judged else None, "text": text}
