"""Les réglages modifiables dans la page : leur nom et leur forme là-bas, leur équivalent dans config.py."""

import shutil
from pathlib import Path

import config
from state import load_json, save_json

AGENTS = {"codex": "ChatGPT", "claude": "Claude", "agy": "Gemini"}
GPUS = ("L4", "A100")
QUALITIES = ("512", "1024_cascade", "1536_cascade")
PIXELS = (1024, 2048, 4096)


def read() -> dict:
    return {
        "output": config.OUTPUT_DIR or "",
        "model": config.IMAGE_MODEL,
        "count": config.PROPOSALS,
        "cut": config.CUTOUT_MODEL,
        "gpu": " → ".join(config.COLAB_GPUS),
        "texture": str(config.TRELLIS["texture_size"]),
        "faces": config.TRELLIS["decimation_target"],
        "quality": config.TRELLIS["pipeline_type"],
        "clay": str(config.CLAY_SIZE),
        "iou": config.VIEW_MIN_IOU,
        "agent": AGENTS[config.AGENT],
        "agentModel": config.AGENT_MODEL,
        "effort": config.AGENT_EFFORT,
        "blender": config.BLENDER,
        "agy": config.AGY,
        "chrome": config.CHROME,
        "port": config.CHROME_PORT,
        "profile": str(config.CHROME_PROFILE),
        "retry": config.GPU_RETRY_S,
        "wait": config.GPU_MAX_WAIT_S,
    }


def write(form: dict) -> None:
    """Enregistre ce qui a changé. ValueError si une valeur est refusée : rien n'est alors enregistré."""
    before = read()
    values, trellis = {}, dict(config.TRELLIS)
    for key in before.keys() & form.keys():
        if form[key] == before[key]:
            continue
        name, convert = FIELDS[key]
        try:
            value = convert(form[key])
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(f"Réglage refusé : « {form[key]} ». {error if isinstance(error, _Refused) else ''}".strip()) from None
        if name in trellis:
            trellis[name] = value
            values["TRELLIS"] = trellis
        else:
            values[name] = value
    if values.keys() & {"AGENT", "AGENT_MODEL", "AGENT_EFFORT"}:
        agent, model, effort = (values.get(name, getattr(config, name)) for name in ("AGENT", "AGENT_MODEL", "AGENT_EFFORT"))
        if effort not in config.AGENT_MODELS[agent].get(model, ("", []))[1]:
            raise ValueError(f"Réglage refusé : {AGENTS[agent]} ne propose pas « {model} » avec la réflexion « {effort} ».")
    if values:
        save_json(load_json(config.SETTINGS_FILE) | values, config.SETTINGS_FILE)
        vars(config).update(values)  # la page relit config ; la pipeline, elle, le recharge à chaque lancement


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


def _program(value: str) -> str:
    if not shutil.which(path := str(Path(value).expanduser())):
        raise _Refused("Ce programme est introuvable.")
    return path


def _folder(value: str) -> str:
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
    "output": ("OUTPUT_DIR", lambda value: _folder(value) if value.strip() else None),
    "model": ("IMAGE_MODEL", _choice(config.IMAGE_MODELS)),
    "count": ("PROPOSALS", _number(1, 8)),
    "cut": ("CUTOUT_MODEL", _text),
    "gpu": ("COLAB_GPUS", _gpus),
    "texture": ("texture_size", _choice(PIXELS, int)),
    "faces": ("decimation_target", _number(1000, 5_000_000)),
    "quality": ("pipeline_type", _choice(QUALITIES)),
    "clay": ("CLAY_SIZE", _choice(PIXELS, int)),
    "iou": ("VIEW_MIN_IOU", _number(0, 1, float)),
    "agent": ("AGENT", lambda value: {label: key for key, label in AGENTS.items()}[value]),
    "agentModel": ("AGENT_MODEL", str),  # vérifiés ensemble dans `write`
    "effort": ("AGENT_EFFORT", str),
    "blender": ("BLENDER", _program),
    "agy": ("AGY", _program),
    "chrome": ("CHROME", _program),
    "port": ("CHROME_PORT", _number(1, 65535)),
    "profile": ("CHROME_PROFILE", _folder),
    "retry": ("GPU_RETRY_S", _number(1, 7200)),
    "wait": ("GPU_MAX_WAIT_S", _number(1, 86400)),
}
