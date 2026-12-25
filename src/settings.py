"""Les réglages modifiables dans la page : leur nom et leur forme là-bas, leur équivalent dans config.py.

Ceux de la machine sont partagés. Ceux des étapes appartiennent à chaque objet, qui part des dernières valeurs utilisées.
"""

import shutil
from pathlib import Path

import config
import projects
from state import card, load_json, origin, pending, save_json, setting

AGENTS = {"codex": "ChatGPT", "claude": "Claude", "agy": "Gemini"}
GPUS = ("L4", "A100")
QUALITIES = ("512", "1024_cascade", "1536_cascade")
PIXELS = (1024, 2048, 4096)


# Ce que chaque étape de la pipeline utilise, donc ce qu'on retient à son départ.
USED = {
    "ideas": ["PROMPT_MODE", "IMAGE_MODEL", "PROPOSALS"],
    "cutout": ["CUTOUT_MODEL"],
    "trellis": ["TRELLIS_ON", "RAW_MODEL", "COLAB_GPUS", "TRELLIS"],
    "clay": ["CLAY_SIZE"],
    "views": ["IMAGE_MODEL"],
    "pick_views": ["VIEW_MIN_IOU", "AUTO_VIEWS"],
    "rebuild": ["AGENT", "AGENT_MODEL", "AGENT_EFFORT"],
}


def machine() -> dict:
    return {
        "blender": config.BLENDER,
        "agy": config.AGY,
        "chrome": config.CHROME,
        "port": config.CHROME_PORT,
        "profile": str(config.CHROME_PROFILE),
        "retry": config.GPU_RETRY_S,
        "wait": config.GPU_MAX_WAIT_S,
        "notifications": config.NOTIFICATIONS,
    }


def of(asset: Path) -> dict:
    """Ceux d'un objet, pour son prochain calcul."""
    return form({name: setting(asset, name) for name in latest()})


def used(asset: Path) -> dict:
    """Ceux qui ont servi à ses résultats, quand on les connaît."""
    return form(card(asset)["used"])


def form(values: dict) -> dict:
    """Les valeurs de config.py présentes dans `values`, sous leur nom et leur forme dans la page."""
    flat = values | values.get("TRELLIS", {})
    if "TRELLIS" in values:
        flat = {"TRELLIS_ON": "colab", "RAW_MODEL": "TRELLIS.2"} | flat  # un brut d'avant ces réglages
    shapes = {"gpu": " → ".join, "texture": str, "clay": str, "agent": AGENTS.__getitem__}
    return {key: shapes.get(key, lambda value: value)(flat[name]) for key, (name, _) in FIELDS.items() if name in flat}


def latest() -> dict:
    """Les dernières valeurs utilisées, tous projets confondus : celles d'un nouvel objet."""
    return {name: getattr(config, name) for names in USED.values() for name in names}


def started(asset: Path, step: str) -> None:
    """Une étape démarre : ses valeurs sont notées dans l'objet, et proposées aux prochains."""
    values = {name: setting(asset, name) for name in USED.get(step, [])}
    if step in ("ideas", "heroes"):  # figées dans la demande, même si l'objet a changé depuis
        asked = pending(asset)
        values = {"PROMPT_MODE": asked["mode"], "IMAGE_MODEL": asked["image_model"], "PROPOSALS": asked["proposals"]}
    elif step == "views" and origin(asset).get("image_model"):  # les vues suivent le modèle du héros : rien n'a été choisi ici
        values = {}
    if values:
        with projects.writing:
            projects.update(asset, used=card(asset).get("used", {}) | values)
            _save({name: value for name, value in values.items() if name != "AUTO_VIEWS"})  # un accord donné pour cet objet seulement


def write_machine(changes: dict) -> None:
    _save(_converted(changes, machine(), {}))


def write(asset: Path, changes: dict) -> None:
    with projects.writing:
        values = _converted(changes, of(asset), {name: setting(asset, name) for name in latest()})
        projects.update(asset, settings=card(asset).get("settings", {}) | values)


def _save(values: dict) -> None:
    with projects.writing:
        save_json(load_json(config.SETTINGS_FILE) | values, config.SETTINGS_FILE)
        vars(config).update(values)  # ce processus relit config ; la pipeline, elle, le recharge à chaque lancement


def _converted(form: dict, before: dict, values: dict) -> dict:
    """Ce qui change, sous les noms de config.py. `values` : les valeurs actuelles. ValueError si une seule est refusée."""
    if unknown := form.keys() - before.keys():
        raise ValueError(f"Réglage inconnu : {', '.join(unknown)}.")
    new = {}
    for key in form:
        if form[key] == before[key]:
            continue
        name, convert = FIELDS[key]
        try:
            value = convert(form[key])
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"Réglage refusé : « {form[key]} ». {error if isinstance(error, _Refused) else ''}".strip()) from None
        if name in config.TRELLIS:
            new["TRELLIS"] = new.get("TRELLIS", values["TRELLIS"]) | {name: value}
        else:
            new[name] = value
    if new.keys() & {"AGENT", "AGENT_MODEL", "AGENT_EFFORT"}:
        agent, model, effort = ((values | new)[name] for name in ("AGENT", "AGENT_MODEL", "AGENT_EFFORT"))
        if effort not in config.AGENT_MODELS[agent].get(model, ("", []))[1]:
            raise ValueError(f"Réglage refusé : {AGENTS[agent]} ne propose pas « {model} » avec la réflexion « {effort} ».")
    return new


class _Refused(ValueError):
    """Un refus dont le message aide l'utilisateur."""


def _number(low: float, high: float, kind: type = int):
    def convert(value):
        number = kind(value)
        if not low <= number <= high:
            raise _Refused(f"Il faut un nombre de {low} à {high}.")
        return number
    return convert


def _choice(options, kind: type = str):
    def convert(value):
        if kind(value) not in options:
            raise ValueError
        return kind(value)
    return convert


def _switch(value: bool) -> bool:
    if not isinstance(value, bool):
        raise ValueError
    return value


def _program(value: str) -> str:
    if not shutil.which(path := str(Path(value).expanduser())):
        raise _Refused("Ce programme est introuvable.")
    return path


def folder(value: str) -> str:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise _Refused("Il faut un chemin complet, qui commence par / ou ~.")
    return str(path)


def _gpus(value: str) -> list[str]:
    gpus = value.split(" → ")
    if not set(gpus) <= set(GPUS):
        raise ValueError
    return gpus


def _text(value: str) -> str:
    if not value.strip():
        raise _Refused("Ce réglage ne peut pas être vide.")
    return value.strip()


# Nom dans la page : (nom dans config.py, ou clé de TRELLIS ; conversion).
FIELDS = {
    "mode": ("PROMPT_MODE", _choice(("ideas", "direct"))),
    "model": ("IMAGE_MODEL", _choice(config.IMAGE_MODELS)),
    "count": ("PROPOSALS", _number(1, 8)),
    "cut": ("CUTOUT_MODEL", _text),
    "where": ("TRELLIS_ON", _choice(("local", "colab"))),
    "raw": ("RAW_MODEL", _choice(config.RAW_MODELS)),
    "gpu": ("COLAB_GPUS", _gpus),
    "texture": ("texture_size", _choice(PIXELS, int)),
    "faces": ("decimation_target", _number(1000, 5_000_000)),
    "quality": ("pipeline_type", _choice(QUALITIES)),
    "clay": ("CLAY_SIZE", _choice(PIXELS, int)),
    "iou": ("VIEW_MIN_IOU", _number(0, 1, float)),
    "autoViews": ("AUTO_VIEWS", _switch),
    "agent": ("AGENT", lambda value: {label: key for key, label in AGENTS.items()}[value]),
    "agentModel": ("AGENT_MODEL", str),  # vérifiés ensemble dans `_converted`
    "effort": ("AGENT_EFFORT", str),
    "blender": ("BLENDER", _program),
    "agy": ("AGY", _program),
    "chrome": ("CHROME", _program),
    "port": ("CHROME_PORT", _number(1, 65535)),
    "profile": ("CHROME_PROFILE", folder),
    "retry": ("GPU_RETRY_S", _number(1, 7200)),
    "wait": ("GPU_MAX_WAIT_S", _number(1, 86400)),
    "notifications": ("NOTIFICATIONS", _switch),
}
