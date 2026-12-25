"""Ce que la page affiche, lu dans les dossiers des objets et dans le travail en cours. Même forme que interface/data.js."""

import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import repeat, takewhile
from pathlib import Path
from urllib.parse import quote

import check
import config
import pipeline
import projects
import settings
from jobs import GPU_UNSURE
from services import flow
from state import card, fingerprint, hero_ready, load_json, origin, pending, series, setting, title
from steps import clay, pick_views, rebuild, trellis, views

# Les fichiers ou dossiers dont un seul dit qu'une étape a déjà été commencée.
STARTED = [(), ("drive.json", "trellis"), ("views",), ("rebuild",)]  # le héros : voir `live`
LOCAL_TASKS = {"TRELLIS.2": ["TRELLIS.2", "Allègement"], "Pixal3D": ["Angle de vue", "Pixal3D", "Redressement"]}  # le brut, sans Colab
# Les quatre étapes de la page, celles de pipeline.STEPS : nom, tâches.
STEPS = [
    ("Héros 2D", ["Idées", "Images Flow", "Choix du héros", "Détourage"]),
    ("Brut 3D", ["Envoi du héros", "GPU Colab", "Accès à Drive", "TRELLIS.2", "Récupération du GLB"]),
    ("Vues de détail", ["Rendus argile", "Avant de l’objet", "Peinture Flow", "Choix des vues", "Grilles"]),
    ("Reconstruction", ["Première passe", "Première critique", "Seconde critique", "Dernière critique", "Rapport de l’agent", "Contrôle final"]),
]


def snapshot(project: str, slug: str, queue) -> dict:
    """`project`, `slug` : ce que la page affiche ; vides ou disparus, la dernière sélection, sinon le premier objet du projet."""
    roots, saved = projects.roots(), projects.selection()
    everything = [(id, asset) for id, root in roots.items() for asset in projects.assets_in(root)]
    owners = {asset.name: id for id, asset in reversed(everything)}  # le premier, comme projects.find
    slug = slug if slug in owners else "" if project in roots else saved["asset"]
    project = owners.get(slug) or next((id for id in (project, saved["project"], *roots) if id in roots), "")
    shown = slug if slug in owners else next((asset.name for id, asset in everything if id == project), None)

    waiting = [name for name in queue.waiting() if name in owners]  # sans ceux dont le projet a disparu
    data = {
        "agents": {label: config.AGENT_MODELS[key] for key, label in settings.AGENTS.items()},
        "machine": settings.machine(),
        "envelope": flow.message("{text}", False, "{n}", "{count}"),
        "projects": [_project(id, root, id in roots) for id, root in projects.known().items()],
        "project": project, "assets": [], "asset": None, "queue": waiting, "paused": any(asset.name in waiting and queue.paused(asset) for _, asset in everything),
        "held": GPU_UNSURE if queue.held else None, "limits": {},
    }
    seen = {}
    for id, asset in everything + [(id, asset) for id, root in roots.items() for asset in projects.assets_in(root, projects.TRASH)]:
        try:
            if seen.setdefault(asset.name, asset) != asset:  # dossier copié à la main dans un autre projet
                raise ValueError(f"il a le même identifiant que {seen[asset.name]}. Renomme ce dossier-ci pour en faire un objet à part")
            line = _line(asset, id, queue)
            if asset.name == shown:
                data["asset"] = line | _details(asset, queue, line)
        except (ValueError, KeyError, TypeError, OSError) as error:  # un fichier abîmé ne doit pas cacher les autres objets
            line = _unreadable(asset, id, error)
            if asset.name == shown and not data["asset"]:
                data["asset"] = line
        data["assets"].append(line | {"trashed": asset.parent.name == projects.TRASH})
    return data


def _project(id: str, root: Path, present: bool) -> dict:
    if not present:
        return {"id": id, "name": root.name, "folders": [], "path": str(root), "output": "", "missing": True}
    about = projects.read(root)
    return {"id": id, "name": about.get("name", root.name), "folders": about.get("folders", []), "path": str(root), "output": about.get("output", ""), "missing": False}


def _line(asset: Path, project: str, queue) -> dict:
    """Ce que la bibliothèque et Suivi montrent d'un objet."""
    about, chosen = card(asset), load_json(asset / "request.json").get("chosen")
    group = projects.group_of(asset)
    if about.get("group"):
        chosen = next((int(path.stem) for path in sorted((asset / "proposals").glob("[0-9]*.png"))), None)
    proposal, hero = asset / "proposals" / f"{chosen or 0:02d}.png", _hero(asset)
    thumb = {f"p{chosen}": proposal} if chosen and proposal.is_file() else {"hero": hero} if hero else {}
    return {
        "slug": asset.name, "name": title(asset), "project": project, "folder": about["folder"], "parent": group and group.name,
        "group": about.get("group", False), "thumb": next(iter(thumb), None), "missing": [], "media": _addresses(asset, thumb),
        "version": about["version"], "auto": about["auto"], "run": {"id": about["run"], "pass": len(check.passes(asset))},
        "steps": _steps(asset, queue),
    }


def _details(asset: Path, queue, line: dict) -> dict:
    """Le reste, pour le seul objet affiché."""
    about, request, result, pictures, passes = card(asset), load_json(asset / "request.json"), _result(asset), media(asset), measured(asset)
    camera = load_json(asset / "views" / "cameras.json")
    report = asset / "rebuild" / "report.md"
    agent = about["used"].get("AGENT")
    addresses = _addresses(asset, pictures)
    job = queue.jobs.get(asset.name)
    asked, heroes = _heroes(asset, addresses)
    return {
        "description": about["description"],
        "references": [{"name": one["name"], "url": addresses[f"ref-{one['file']}"]} for one in about["references"] if f"ref-{one['file']}" in addresses],
        "media": addresses,
        "series": asked, "heroes": heroes,
        "run": line["run"] | {
            "front": next((view for view, turn in clay.TURNS.items() if turn == camera.get("turn")), None),
            "raw": {"name": result["imported"], "url": f"model/{quote(asset.name)}/raw"} if "imported" in result else None,
            "hero": (request.get("chosen") if request else 1) if hero_ready(asset) else None,
            "extra": bool((pending(asset) or {}).get("extra")),
            "imageModel": origin(asset).get("image_model"),
            "reference": _reference(asset),
            "agent": settings.AGENTS[agent] if agent and (asset / "rebuild").exists() else None,
            "model": rebuild.done(asset), "exported": rebuild.exported(asset),
            "gpu": result.get("gpu_name", "").removeprefix("NVIDIA ") or None,
            "started": job.started if job else None,
            "ended": job.ended if job else None,
        },
        "views": _views(asset, queue, pictures),
        "passes": passes,
        "critiques": [_critique(path) for path in sorted((asset / "rebuild").glob("critique_[0-9].md"))],
        "defects": check.defects(asset / "rebuild"),
        "report": report.read_text() if report.is_file() else None,
        "events": [{key: event[key] for key in ("time", "text", "tool", "level")} for event in queue.events if event["asset"] == asset.name],
        "settings": settings.of(asset), "used": settings.used(asset),
    }


def _unreadable(asset: Path, project: str, error: Exception) -> dict:
    steps = [{"name": name, "tasks": tasks, "time": "", "summary": "", "status": "blocked", "finished": 0} for name, tasks in STEPS]
    steps[0] |= {"status": "error", "message": f"Problème avec {asset} : {error}"}
    return {
        "slug": asset.name, "name": asset.name, "project": project, "folder": "", "parent": None, "group": False,
        "thumb": None, "missing": [], "media": {}, "version": 1, "auto": [False] * 4, "steps": steps,
        "run": {"id": None, "pass": 0, "front": None, "raw": None, "hero": None, "extra": False, "imageModel": None, "reference": None, "agent": None, "model": False, "exported": None, "gpu": None, "started": None, "ended": None},
        "description": "", "references": [], "series": [], "heroes": [], "views": [], "passes": [], "critiques": [], "defects": [], "report": None, "events": [], "settings": None,
    }


def _addresses(asset: Path, pictures: dict[str, Path]) -> dict[str, str]:
    return {name: f"files/{quote(asset.name)}/{quote(name)}?{path.stat().st_mtime_ns}" for name, path in pictures.items()}


def _hero(asset: Path) -> Path | None:
    return next((asset / name for name in pipeline.HERO if (asset / name).is_file()), None)


def _reference(asset: Path) -> str | None:
    """Ce qui distingue ce héros d'un autre, même entre deux objets : deux scores ne se comparent que sur le même."""
    path = next((asset / name for name in reversed(pipeline.HERO) if (asset / name).is_file()), None)
    return path and _cached_print(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=100)
def _cached_print(path: Path, _time: int) -> str:
    return fingerprint([path])


def media(asset: Path) -> dict[str, Path]:
    """Les images d'un objet, sous le nom que la page leur donne."""
    folder, passes = asset / "views", check.passes(asset)
    found = {f"p{int(path.stem)}": path for path in (asset / "proposals").glob("[0-9]*.png")}
    found |= {f"ref-{path.name}": path for path in (asset / "refs").glob("*")}
    found["hero"] = _hero(asset) or asset / "hero.png"
    found["raw"] = passes[-1] / "raw_hero.png" if passes else folder / "clay_front.png"  # en couleur dès la première passe
    for view in pick_views.VIEWS:
        found |= {view: folder / f"{view}.png", f"clay_{view}": folder / f"clay_{view}.png", f"grid{view}": folder / "grid" / f"{view}.png"}
        found |= {path.stem: path for path in views.attempts(asset, view)}
    for path in passes:
        found[f"r{int(path.name)}"] = path / "render_hero.png"
        found["sheet"] = path / "sheet_hero.png"
    return {name: path for name, path in found.items() if path.is_file()}


def _local(asset: Path) -> bool:
    """Le brut vient, ou viendra, de cette machine."""
    return (asset / "trellis" / "local").is_dir() or not trellis.done(asset) and trellis.local(asset)


def _raw_model(asset: Path) -> str:
    """Le modèle du brut de cette machine, fait ou à faire."""
    return _result(asset).get("model", "TRELLIS.2") if trellis.done(asset) else setting(asset, "RAW_MODEL")


def _result(asset: Path) -> dict:
    raw = trellis.raw_glb(asset)
    return load_json(raw.with_name("result.json")) if raw else {}


def live(asset: Path, queue) -> tuple[int | None, str]:
    """L'étape de la page à faire maintenant, et son état : None et "done" si l'objet est terminé."""
    number, about = pipeline.current(asset), card(asset)
    if number is None:
        return None, "done"
    if job := queue.running(asset.name):
        return number, "stopping" if job.stopped else "waiting" if job.question else "running"
    if asset.name in queue.waiting():
        return number, "queued"
    for name, status in (("failed", "error"), ("question", "waiting")):
        if (about.get(name) or {}).get("step") == number:  # sinon ses fichiers ont été changés à la main depuis
            return number, status
    if number and not about["run"]:  # une copie qui n'a jamais calculé, même faite à partir d'une passe
        return number, "ready"
    if pending(asset) if number == 0 else any((asset / name).exists() for name in STARTED[number]):  # un héros choisi n'attend plus que son détourage
        return number, "stopped"
    return number, "ready" if number or hero_ready(asset) or about["description"] else "draft"


def _steps(asset: Path, queue) -> list[dict]:
    steps, passes = [], len(check.passes(asset))
    question = queue.question(asset)  # le fil qui écoute la pipeline peut la retirer entre deux lignes
    current, status = live(asset, queue)
    if status == "waiting" and not question:
        status = "running"
    for number, ((name, tasks), modules) in enumerate(zip(STEPS, pipeline.steps_of(asset))):
        tasks = tasks[:2] if card(asset).get("group") else LOCAL_TASKS[_raw_model(asset)] if number == 1 and _local(asset) else tasks
        finished = len(list(takewhile(lambda module: module.done(asset), modules)))
        step = {"name": name, "tasks": tasks, "time": "", "summary": _summary(number, asset, passes)}
        if finished == len(modules) and number != current:  # elle a pu finir depuis `live` : la suivante serait bloquée par rien
            step |= {"status": "done", "finished": len(tasks), "badge": step["summary"]}
            if number == 1 and (seconds := _result(asset).get("duration_s")):
                step["time"] = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
        elif number != current:
            step |= {"status": "blocked", "finished": 0}
        else:
            step |= {"status": status, "finished": _finished(number, finished, asset, queue, passes)}
            if status == "waiting":
                step |= {"question": question["name"], "url": question.get("url")}
            elif status == "running":
                step["summary"] = queue.jobs[asset.name].latest
            elif status == "queued":
                step["reason"] = queue.reason(asset)
            elif status == "error":
                step["message"] = (card(asset).get("failed") or {}).get("message", "")  # il a pu repartir entre deux lignes
        steps.append(step)
    return steps


def _finished(number: int, modules: int, asset: Path, queue, passes: int) -> int:
    """Le nombre de tâches faites, dans une étape qui n'est pas terminée."""
    if number == 1:
        return job.task if (job := queue.running(asset.name)) and job.step == "trellis" else 0
    if number == 2:  # l'argile compte deux tâches : le rendu, puis l'avant
        return modules + 1 if modules else int((asset / "views" / "cameras.tmp").is_file())
    if number == 3:
        folder = asset / "rebuild"
        if (folder / "report.md").is_file():  # écrit en dernier : reste le contrôle final, même s'il manque une critique
            return len(STEPS[number][1]) - 1
        critiques = [(folder / f"critique_{n}.md").is_file() for n in (1, 2, 3)]
        return len(list(takewhile(bool, [bool(passes), *critiques])))
    return modules


def _summary(number: int, asset: Path, passes: int) -> str:
    if number == 0:
        if origin(asset).get("mode") == "import" and hero_ready(asset):
            return "Image importée"
        count = len(list((asset / "proposals").glob("[0-9]*.png")))
        return f"{count} proposition{'s' if count > 1 else ''}" if count else "Héros déposé à la main" if hero_ready(asset) else ""
    if number == 1:
        faces = _result(asset).get("face_count")
        if "imported" in _result(asset):
            return "GLB importé"
        model = _result(asset).get("model", "TRELLIS.2")
        return f"{model} · {faces:,} faces".replace(",", " ") if faces else model
    if number == 2:
        count = sum((asset / "views" / f"{view}.png").is_file() for view in pick_views.VIEWS)
        return f"{count} vue{'s' if count > 1 else ''} sur {len(pick_views.VIEWS)}"
    return f"Passe {passes:03d}" if passes else "Aucune passe"


def _heroes(asset: Path, addresses: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """Les séries et leurs images. Un héros déposé à la main forme une série importée."""
    if not (every := series(asset)):
        if not (hero := _hero(asset)):
            return [], []
        file = {"name": hero.name, "url": addresses["hero"]}
        one = {"id": 1, "mode": "import", "file": file, "cut": hero.name == "hero_cut.png", "description": card(asset)["description"], "references": [], "count": 1, "byHand": True}
        return [one], [{"number": 1, "name": title(asset), "image": "hero", "series": 1, "model": None, "sent": None}]
    titles = [idea.get("title", "") for idea in load_json(asset / "ideas.json") or []]
    drawn = load_json(asset / "images.json")
    numbers = sorted(int(path.stem) for path in (asset / "proposals").glob("[0-9]*.png"))  # Flow peut en oublier
    shown = [
        {
            "id": n, "mode": one["mode"], "model": one["image_model"], "count": one["proposals"], "description": one["subject"],
            "references": [{"name": ref["name"], "url": addresses[key]} for ref in one["references"] if (key := f"ref-{ref['file']}") in addresses],
        }
        | ({"file": {"name": one["file"], "url": addresses.get(f"p{one['first']}")}, "cut": one["cut"]} if one["mode"] == "import" else {})
        for n, one in enumerate(every, start=1)
    ]
    heroes = []
    for n in numbers:
        id = sum(one["first"] <= n for one in every)
        asked = every[id - 1]
        if asked["mode"] == "import":
            name = Path(asked["file"]).stem
        else:
            name = f"Essai {n - asked['first'] + 1}" if asked["mode"] == "direct" else titles[n - 1] if n <= len(titles) else ""
        heroes.append({"number": n, "name": name, "image": f"p{n}", "series": id} | (drawn.get(str(n)) or {"model": None, "sent": None}))
    return shown, heroes


def _views(asset: Path, queue, pictures: dict[str, Path]) -> list[dict]:
    kept = (queue.question(asset) or {}).get("kept", {})
    tries = {view: views.attempts(asset, view) for view in pick_views.VIEWS}
    with ThreadPoolExecutor() as pool:  # à la première lecture, chaque score prend plus de 100 ms
        scores = {view: pool.map(_score, repeat(asset / "views" / f"clay_{view}.png"), paths) for view, paths in tries.items()}
    result = []
    for view, paths in tries.items():
        attempts = [{"image": path.stem, "score": score} for path, score in zip(paths, scores[view])]
        latest = attempts[-1]["image"] if attempts else None
        result.append({"id": view, "image": view if view in pictures else latest, "kept": kept.get(view, len(attempts) - 1), "attempts": attempts})
    return result


def _score(clay_file: Path, painted_file: Path) -> float | None:
    if not clay_file.is_file():
        return None
    return _cached_score(clay_file, clay_file.stat().st_mtime_ns, painted_file, painted_file.stat().st_mtime_ns)


@lru_cache(maxsize=1000)
def _cached_score(clay_file: Path, _clay_time: int, painted_file: Path, _painted_time: int) -> float:
    return pick_views.score(clay_file, painted_file)


def measured(asset: Path) -> list[dict]:
    """Les mesures de chaque passe. `asset` : ou le dossier d'une reprise."""
    measures = [load_json(path / "measures.json") for path in check.passes(asset)]
    return [{"score": m["silhouettes"]["hero"] * 100, "triangles": m["triangles"], "open": len(m["pieces_non_etanches"])} for m in measures]


def _critique(path: Path) -> dict:
    text = path.read_text()
    judged = re.search(r"passe (\d+)", text.partition("\n")[0])  # son titre ; None si l'agent ne l'y a pas mis
    return {"number": int(path.stem[-1]), "pass": int(judged[1]) if judged else None, "text": text}
