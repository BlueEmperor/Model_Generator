"""Étape 1a : les idées. Antigravity (Gemini) invente un titre, une description et une palette par proposition."""

import json
import subprocess
from pathlib import Path

import config
import link
from state import hero_ready, save_json

TIMEOUT_S = 300
FIELDS = ("title", "brief", "palette")
SCHEMA = {
    "type": "object",
    "properties": {
        "ideas": {
            "type": "array",
            "items": {"type": "object", "properties": {f: {"type": "string"} for f in FIELDS}, "required": list(FIELDS)},
        }
    },
    "required": ["ideas"],
}


def done(asset: Path) -> bool:
    return hero_ready(asset) or ((asset / "request.json").is_file() and _missing(asset) <= 0)  # pas de demande : un brouillon


def run(assets: list[Path]) -> None:
    for asset in assets:
        subject = json.loads((asset / "request.json").read_text())["subject"]
        ideas = _load(asset)
        link.event("Gemini", f"{_missing(asset)} idée(s) demandée(s)", asset)
        new = _ask(subject, _missing(asset), [idea["title"] for idea in ideas])
        link.event("Gemini", "Idées : " + ", ".join(idea["title"] for idea in new), asset)
        save_json(ideas + new, asset / "ideas.json")


def _load(asset: Path) -> list[dict]:
    path = asset / "ideas.json"
    return json.loads(path.read_text()) if path.is_file() else []


def _missing(asset: Path) -> int:
    request = json.loads((asset / "request.json").read_text())
    return request["proposals"] * request["series"] - len(_load(asset))


def _ask(subject: str, count: int, already_proposed: list[str]) -> list[dict]:
    lines = [
        f"You are the art director of a 3D asset library. Invent {count} design ideas for this asset: {subject}",
        "Have good ideas and surprise me: make them genuinely different from each other (silhouette family, "
        "role, size class, design language, color scheme). Avoid generic or cliched designs.",
        "Each idea will become one image, then a 3D model: one single solid object, readable chunky shapes, "
        "no translucent membranes, no thin wire lattices, no floating detached parts.",
        "For each idea give a short title, a 2 to 4 sentence English design brief describing only the object "
        "(shape, proportions, focal parts, materials, surface detail) and a palette of 3 colors. Do not mention "
        "camera, view angle, lighting or background: they are added separately.",
    ]
    if already_proposed:
        lines.append(f"Already proposed, do something else: {', '.join(already_proposed)}.")
    lines.append("Answer only with the ideas. Do not use any tool and do not generate images.")

    result = subprocess.run(
        [config.AGY, "-p", "\n".join(lines), "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
         "--print-timeout", f"{TIMEOUT_S}s"],
        stdin=subprocess.DEVNULL,  # sinon agy peut attendre une saisie sans fin
        capture_output=True, text=True, timeout=TIMEOUT_S + 60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"agy a échoué : {(result.stderr or result.stdout).strip()[-500:]}")
    answer = json.loads(result.stdout)
    ideas = (answer.get("structured_output") or {}).get("ideas") or []
    if answer.get("status") != "SUCCESS" or len(ideas) < count:
        raise RuntimeError(f"agy a rendu {len(ideas)} idée(s) sur {count} : {answer.get('error') or answer.get('status')}")
    return ideas[:count]
