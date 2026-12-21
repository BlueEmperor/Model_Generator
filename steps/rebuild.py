"""Étape 4 : la reconstruction. Un agent reconstruit l'objet par script Blender : rebuild/model.glb."""

import json
import shutil
import sys
from pathlib import Path

import check
import config
from services import sandbox
from steps import grid, pick_views

GUIDES = config.ROOT / "consignes"
# Tout ce que l'agent peut lire : de quoi lancer le contrôle, et les références de son objet. Ni les autres objets, ni les autres propositions.
TOOLS = ["check.py", "config.py", "board.py", "state.py", "services", "steps", "blender_scripts", "consignes", ".venv"]
REFERENCES = ["hero.png", "hero_cut.png", "trellis", "views/cameras.json", "views/grid", "views/clay_*.png", *(f"views/{view}.png" for view in pick_views.VIEWS)]
PROMPT = """Reconstruis l'objet 3D « {name} » en suivant {guide}, à lire en entier avant de commencer.
Dossier de l'objet : {asset}
Commande de contrôle : {python} {check} {asset}
Blender, pour mesurer le brut : {blender} -b --factory-startup --python <script>
Consignes du critique : {critique}"""


def done(asset: Path) -> bool:
    return (asset / "rebuild" / "model.glb").is_file()


def run(assets: list[Path]) -> None:
    for asset in assets:
        if not grid.done(asset) or not (asset / "hero_cut.png").is_file():
            print(f"[RECONSTRUCTION] {asset.name} : vues graduées ou hero_cut.png manquants, objet ignoré.")
            continue
        print(f"[RECONSTRUCTION] {asset.name} : confiée à {config.AGENT}, cela peut être long...", flush=True)
        try:
            _rebuild(asset)
        except RuntimeError as error:  # les objets suivants gardent leur chance
            print(f"[RECONSTRUCTION] {asset.name} : {error}\nRelance la pipeline pour reprendre le travail commencé.")


def _rebuild(asset: Path) -> None:
    folder = asset / "rebuild"
    folder.mkdir(exist_ok=True)
    report = folder / "report.md"
    report.unlink(missing_ok=True)  # l'agent l'écrit en dernier : sa présence dit que le travail est fini
    prompt = PROMPT.format(
        name=asset.name, asset=asset, guide=GUIDES / "reconstruction.md", critique=GUIDES / "critique.md",
        python=sys.executable, check=config.ROOT / "check.py", blender=config.BLENDER,
    )
    code = run_agent(asset, prompt)
    if code != 0 or not report.is_file():
        raise RuntimeError(f"{config.AGENT} s'est arrêté avant la fin (code {code}).")
    for n in (1, 2):
        if not (folder / f"critique_{n}.md").is_file():
            print(f"[RECONSTRUCTION] {asset.name} : attention, la critique {n} n'a pas été faite.")

    final = check.check(asset)  # refait ici : le modèle livré est bien celui de build.py
    (final / "model.glb").copy(folder / "model.tmp")
    (folder / "model.tmp").replace(folder / "model.glb")
    print(f"[RECONSTRUCTION] {asset.name} : {folder / 'model.glb'}\n{report.read_text()}")


def run_agent(asset: Path, prompt: str) -> int:
    """Lance l'agent enfermé : il n'écrit que dans rebuild/."""
    readable = [config.ROOT / tool for tool in TOOLS] + [path for pattern in REFERENCES for path in asset.glob(pattern)]
    blender = Path(shutil.which(config.BLENDER)).resolve().parent
    home, env = {}, {"PATH": f"{blender}:/usr/bin:/bin"}
    if config.AGENT == "codex":
        home[config.CODEX_LOGIN] = ".codex/auth.json"  # il y renouvelle sa connexion
    elif config.AGENT == "claude":  # le jeton du moment, sans de quoi le renouveler : la connexion de l'utilisateur ne risque rien
        env["CLAUDE_CODE_OAUTH_TOKEN"] = json.loads(config.CLAUDE_LOGIN.read_text())["claudeAiOauth"]["accessToken"]
    elif config.AGENT == "agy":
        home = {config.AGY_LOGIN / name: f".gemini/{name}" for name in config.AGY_LOGIN_FILES}
        env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/run/user/absent"  # trousseau injoignable : sans adresse, agy ne se rabat pas sur son fichier
    return sandbox.run(
        [*config.AGENTS[config.AGENT], prompt], cwd=asset, readable=[blender, *readable],
        writable=[asset / "rebuild"], home=home, env=env,
    )
