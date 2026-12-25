"""Étape 4 : la reconstruction. Un agent reconstruit l'objet par script Blender : rebuild/model.glb.

Repartir d'une passe, avec une demande facultative : PYTHONPATH=src uv run python -m steps.rebuild <dossier de l'objet> 3 "Affine la lame"
"""

import json
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import check
import config
import link
from services import blender, sandbox
from state import file_name, load_json, new_archive, save_json, setting, title
from steps import grid, pick_views, trellis

GUIDES = config.ROOT / "consignes"
# Tout ce que l'agent peut lire : de quoi lancer le contrôle, et les références de son objet. Ni les autres objets, ni les autres propositions.
TOOLS = ["check.py", "outils.py", "camera.py", "config.py", "link.py", "state.py", "services", "steps", "blender_scripts"]
REFERENCES = ["hero.png", "hero_cut.png", "trellis", "views/cameras.json", "views/camera_heros.json", "views/grid", "views/clay_*.png", *(f"views/{view}.png" for view in pick_views.VIEWS)]
PROMPT = """Reconstruis l'objet 3D « {name} » en suivant {guide}, à lire en entier avant de commencer.
Dossier de l'objet : {asset}
Commande de contrôle : {check}
Outils, à donner aussi au critique : {tools} <commande>
Blender, pour une mesure que les outils ne donnent pas : {blender} -b --factory-startup --python <script>
Consignes du critique : {critique}"""
RESTART = """

Ce travail repart de la passe {number:03d} : tout ce qui l'a suivie a été retiré, des notes ou une critique peuvent donc manquer. S'il n'y a pas encore de passe plus récente, regarde ses images, situe-la dans la procédure, mets rebuild/notes.md à jour, puis continue à partir de là, critiques comprises. rebuild/build.py est parti de celui de cette passe ; s'il en diffère déjà, un agent précédent l'a modifié sans le contrôler."""
GUIDANCE = """

Demande de l'utilisateur, prioritaire sur tes choix et sur le héros. Recopie-la dans rebuild/notes.md, elle reste valable pour la suite :
{message}"""


def done(asset: Path) -> bool:
    return (asset / "rebuild" / "model.glb").is_file()


def run(assets: list[Path]) -> None:
    for asset in assets:
        if not grid.done(asset) or not (asset / "hero_cut.png").is_file():
            link.event("Reconstruction", "Vues graduées ou hero_cut.png manquants, objet ignoré", asset, "warning")
            continue
        link.event("Reconstruction", f"Confiée à {setting(asset, 'AGENT_MODEL')} (réflexion {setting(asset, 'AGENT_EFFORT')}), cela peut être long", asset)
        try:
            _rebuild(asset)
        except RuntimeError as error:  # les objets suivants gardent leur chance
            link.event("Reconstruction", f"{error} Reprends pour continuer le travail commencé.", asset, "error")


def restart(asset: Path, number: int, message: str = "") -> None:
    """Prépare un nouveau travail à partir d'une passe ; `run` le lance. Aucun agent ne doit travailler sur l'objet.

    L'ancien travail part en entier dans archives/, que l'agent ne voit pas : la suite de la passe ne peut pas l'influencer.
    """
    folder, fresh = asset / "rebuild", asset / "rebuild.tmp"
    branch(asset, number, fresh, message)
    folder.rename(new_archive(asset) / "rebuild")
    fresh.rename(folder)


def branch(asset: Path, number: int, fresh: Path, message: str = "") -> None:
    """Écrit dans `fresh` le travail tel qu'il était à cette passe, sans toucher à celui de l'objet."""
    folder, passes = asset / "rebuild", check.passes(asset)
    kept = [p for p in passes if int(p.name) <= number]
    if not kept or int(kept[-1].name) != number:
        raise ValueError(f"{title(asset)} : la passe {number:03d} n'existe pas.")
    start = kept[-1]

    shutil.rmtree(fresh, ignore_errors=True)
    for source in kept:
        shutil.copytree(source, fresh / "passes" / source.name)
    shutil.copyfile(start / "build.py", fresh / "build.py")
    # Les notes du moment ne décrivent la dernière passe que si elle a été livrée ; sinon elles parlent d'un essai abandonné.
    memory = folder if start == passes[-1] and done(asset) else start
    for path in [path for pattern in check.MEMORY for path in memory.glob(pattern)]:
        for place in (fresh, fresh / "passes" / start.name):
            shutil.copyfile(path, place / path.name)
    message = message.strip()
    (fresh / "reprise.md").write_text(RESTART.format(number=number) + (GUIDANCE.format(message=message) if message else ""))


def place_camera(asset: Path) -> None:
    """Écrit views/camera_heros.json : la caméra qui voit le brut comme le héros. Effacée avec les vues, donc refaite si le brut ou son avant change."""
    path = asset / "views" / "camera_heros.json"
    if path.is_file():
        return
    import camera  # scipy, lent à charger : seulement ici, pas à chaque départ de la pipeline

    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / "brut.npz"
        blender.run(config.CODE / "blender_scripts" / "raw_points.py", trellis.raw_glb(asset), load_json(asset / "views" / "cameras.json")["turn"], output)
        with np.load(output) as raw:
            x, y, z = raw["points"].T
            points, faces = np.stack([x, z, -y], 1), raw["faces"]  # le repère d'un GLB, celui qu'attend camera.py
    with Image.open(asset / "hero_cut.png") as image:
        hero = image.convert("RGBA")
    fov, rotation, overlap = camera.find(points, faces, hero)
    save_json(camera.place(points, faces, hero, fov, rotation) | {"overlap": round(overlap, 3)}, path)


def _rebuild(asset: Path) -> None:
    folder, fresh = asset / "rebuild", asset / "rebuild.tmp"
    if fresh.is_dir() and not folder.exists():  # `restart` coupé juste avant sa dernière ligne
        fresh.rename(folder)
    folder.mkdir(exist_ok=True)
    place_camera(asset)
    report = folder / "report.md"
    report.unlink(missing_ok=True)  # l'agent l'écrit en dernier : sa présence dit que le travail est fini
    prompt = PROMPT.format(
        name=title(asset), asset=asset, guide=GUIDES / "reconstruction.md", critique=GUIDES / "critique.md",
        check=_command("check.py", asset), tools=_command("outils.py", asset), blender=shlex.quote(config.BLENDER),
    )
    restarted = folder / "reprise.md"  # sur le disque : la demande survit à une interruption
    if restarted.is_file():
        prompt += restarted.read_text()
    code = run_agent(asset, prompt)
    if code != 0 or not report.is_file():
        raise RuntimeError(f"{setting(asset, 'AGENT')} s'est arrêté avant la fin (code {code}).")
    for warning in _unfinished(folder):
        link.event("Reconstruction", warning, asset, "warning")

    final = check.check(asset)  # refait ici : le modèle livré est bien celui de build.py
    (final / "model.glb").copy(folder / "model.tmp")
    (folder / "model.tmp").replace(folder / "model.glb")
    restarted.unlink(missing_ok=True)
    link.event("Reconstruction", "Modèle livré : rebuild/model.glb", asset)
    try:
        export(asset)
    except OSError as error:  # le modèle est livré quand même, et la page propose de refaire la copie
        link.event("Reconstruction", f"Copie impossible dans le dossier de sortie : {error}", asset, "warning")


def _command(tool: str, asset: Path) -> str:
    return shlex.join([sys.executable, str(config.CODE / tool), str(asset)])


def _unfinished(folder: Path) -> list[str]:
    """Ce que l'agent a laissé de côté : à dire, sans refuser son travail."""
    critiques = sorted(folder.glob("critique_[0-9].md"))
    found = [f"La critique {n} n'a pas été faite" for n in (1, 2, 3) if folder / f"critique_{n}.md" not in critiques]
    if critiques and (folder / "build.py").stat().st_mtime_ns > max(path.stat().st_mtime_ns for path in critiques):
        found.append("Le modèle a changé après la dernière critique : cette version n'a pas été jugée")
    if left := [str(one["number"]) for one in check.defects(folder) if one["open"] and one["priority"] == 1]:
        found.append(f"Défauts importants encore ouverts dans defauts.md : n° {', '.join(left)}")
    return found


def export_path(asset: Path) -> Path | None:
    """La place du modèle livré dans le dossier de sortie du projet ; None s'il n'en a pas."""
    output = load_json(asset.parent.parent / "projet.json").get("output")
    # La fin de l'identifiant distingue deux titres identiques, et retrouve la copie précédente du même objet.
    return Path(output) / f"{file_name(title(asset))} {asset.name.rpartition('-')[2]}.glb" if output else None


def export(asset: Path) -> None:
    if path := export_path(asset):
        path.parent.mkdir(parents=True, exist_ok=True)
        (asset / "rebuild" / "model.glb").copy(path)


def exported(asset: Path) -> bool | None:
    """None s'il n'y a rien à copier. Une copie coupée ou remplacée par une autre passe n'a pas la même taille."""
    model, path = asset / "rebuild" / "model.glb", export_path(asset)
    if not path or not model.is_file():
        return None
    return path.is_file() and path.stat().st_size == model.stat().st_size


def run_agent(asset: Path, prompt: str) -> int:
    """Lance l'agent enfermé : il n'écrit que dans rebuild/."""
    settings = [config.SETTINGS_FILE] if config.SETTINGS_FILE.is_file() else []  # le contrôle lit les mêmes réglages
    readable = [config.CODE / tool for tool in TOOLS] + [GUIDES, config.ROOT / ".venv"] + settings + [path for pattern in REFERENCES for path in asset.glob(pattern)]
    agent = setting(asset, "AGENT")
    blender = Path(shutil.which(config.BLENDER)).resolve().parent
    home, env = {}, {"PATH": f"{blender}:/usr/bin:/bin"}
    if agent == "codex":
        home[config.CODEX_LOGIN] = ".codex/auth.json"  # il y renouvelle sa connexion
    elif agent == "claude":  # le jeton du moment, sans de quoi le renouveler : la connexion de l'utilisateur ne risque rien
        env["CLAUDE_CODE_OAUTH_TOKEN"] = json.loads(config.CLAUDE_LOGIN.read_text())["claudeAiOauth"]["accessToken"]
    elif agent == "agy":
        home = {config.AGY_LOGIN / name: f".gemini/{name}" for name in config.AGY_LOGIN_FILES}
        env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/absent"  # trousseau injoignable : sans adresse, agy ne se rabat pas sur son fichier
    command = [part.format(model=setting(asset, "AGENT_MODEL"), effort=setting(asset, "AGENT_EFFORT")) for part in config.AGENTS[agent]]
    return sandbox.run(
        [*command, prompt], cwd=asset, readable=[blender, *readable],
        writable=[asset / "rebuild"], home=home, env=env,
    )


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    restart(target, int(sys.argv[2]), " ".join(sys.argv[3:]))
    run([target])
