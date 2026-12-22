"""Ce qui est déjà consommé de chaque abonnement, demandé au CLI de l'agent. Aucun message n'est envoyé à un modèle : c'est gratuit.

Une limite : {"name": "5 h", "used": % consommé, "reset": heure de remise à zéro en secondes, ou None}.
"""

import json
import re
import subprocess
import tempfile
import time
from datetime import datetime
from threading import Timer
from zoneinfo import ZoneInfo

import config

TIMEOUT_S = 40


def read(agent: str) -> list[dict]:
    """`agent` : une clé de config.AGENTS. RuntimeError si le CLI ne donne aucune limite (déconnecté, format changé...)."""
    limits = {"codex": _codex, "claude": _claude, "agy": _agy}[agent]()
    if not limits:
        raise RuntimeError(f"{agent} n'a pas donné ses limites.")
    return limits


def _codex() -> list[dict]:
    requests = [
        {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "model_generator", "version": "2"}}},
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read"},
    ]
    with subprocess.Popen(["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as process:
        timer = Timer(TIMEOUT_S, process.kill)
        timer.start()
        try:
            process.stdin.write("".join(json.dumps(request) + "\n" for request in requests))
            process.stdin.flush()  # rester ouvert : fermer l'entrée arrêterait le serveur avant sa réponse
            answers = (json.loads(line) for line in process.stdout)
            answer = next((a for a in answers if a.get("id") == 2), {})
        finally:
            timer.cancel()
            process.kill()
    return parse_codex(answer.get("result") or {})


def parse_codex(result: dict) -> list[dict]:
    limits = []
    for group in (result.get("rateLimitsByLimitId") or {"": result.get("rateLimits") or {}}).values():
        for window in filter(None, (group.get("primary"), group.get("secondary"))):
            minutes = window.get("windowDurationMins") or 0
            name = "Semaine" if minutes == 10080 else f"{minutes // 60} h"
            if group.get("limitName"):
                name += f" · {group['limitName']}"
            limits.append({"name": name, "used": window["usedPercent"], "reset": window.get("resetsAt")})
    return limits


def _claude() -> list[dict]:
    # Dans un dossier vide : les réglages du projet n'ont rien à faire ici.
    with tempfile.TemporaryDirectory() as folder:
        return parse_claude(_run(["claude", "-p", "/usage", "--no-session-persistence"], folder), time.time())


def parse_claude(text: str, now: float) -> list[dict]:
    """Claude n'a que du texte : « Current week (all models): 3% used · resets Dec 29, 12pm (Europe/Paris) »."""
    limits = []
    for kind, model, used, end in re.findall(r"^Current (session|week)(?: \((.+?)\))?: (\d+)% used(.*)$", text, re.MULTILINE):
        name = "5 h" if kind == "session" else "Semaine" + (f" · {model}" if model not in ("", "all models") else "")
        limits.append({"name": name, "used": int(used), "reset": _claude_date(end, now)})
    return limits


def _claude_date(text: str, now: float) -> float | None:
    found = re.search(r"resets (\w+ \d+), (\d+)(:\d+)?([ap]m) \((.+?)\)", text)
    if not found:
        return None
    day, hour, minutes, half, zone = found.groups()
    zone = ZoneInfo(zone)
    year = datetime.fromtimestamp(now, zone).year
    dates = [datetime.strptime(f"{y} {day} {hour}{minutes or ':00'}{half}", "%Y %b %d %I:%M%p").replace(tzinfo=zone).timestamp() for y in (year, year + 1)]
    return dates[0] if dates[0] > now - 86400 else dates[1]  # l'année n'est pas écrite


def _agy() -> list[dict]:
    return parse_agy(json.loads(_run([config.AGY, "usage", "--json"])))


def parse_agy(answer: dict) -> list[dict]:
    names = {"5h": "5 h", "weekly": "Semaine"}
    return [
        {"name": names.get(bucket["window"], bucket["window"]), "used": round(100 * (1 - bucket["remaining_fraction"])),
         "reset": datetime.fromisoformat(bucket["reset_time"]).timestamp() if bucket.get("reset_time") else None}
        for group in answer["command"]["data"]["groups"] if group["name"].startswith("Gemini")
        for bucket in sorted(group["buckets"], key=lambda bucket: bucket["window"] != "5h")
    ]


def _run(command: list[str], folder: str | None = None) -> str:
    return subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=TIMEOUT_S, check=True).stdout
