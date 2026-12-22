"""Le seul lien entre la pipeline et l'interface : ce qu'elle raconte, et ce qu'elle demande à l'utilisateur."""

from multiprocessing.connection import Connection
from pathlib import Path

from state import card, title

channel: Connection | None = None  # vers jobs.py, posé par pipeline.py ; None quand une étape est lancée seule


class Waiting(Exception):
    """L'objet attend l'utilisateur : ce lancement se termine, un autre continuera avec sa réponse."""


def event(tool: str, text: str, asset: Path | None = None, level: str | None = None) -> None:
    """Une ligne du journal. `level` : "warning" ou "error"."""
    print(f"[{tool}] {f'{title(asset)} : ' if asset else ''}{text}", flush=True)
    _send("event", tool=tool, text=text, asset=asset and asset.name, level=level)


def step(name: str) -> None:
    _send("step", name=name)


def pause() -> None:
    """L'étape suivante attend l'utilisateur : son Auto est coupé."""
    _send("pause")


def relay() -> None:
    """La suite demande un autre outil : l'objet libère le sien et retourne dans la file."""
    _send("relay")


def hold() -> None:
    """Aucun autre objet ne doit se servir du même outil avant que l'utilisateur ait vérifié."""
    _send("hold")


def task(number: int) -> None:
    """La tâche en cours du brut 3D : la seule étape dont l'avancement ne se lit pas dans les fichiers."""
    _send("task", number=number)


def answer(name: str, asset: Path) -> dict | None:
    """La réponse que la page a laissée dans la fiche de l'objet, si elle répond à cette question."""
    left = card(asset).get("answer") or {}
    return left if left.get("name") == name else None


def ask(name: str, **details) -> None:
    """Pose une question et libère l'outil : la page peut y répondre dans une heure, ou après un redémarrage."""
    _send("ask", question={"name": name, **details})
    raise Waiting


def waiting(name: str | None, **details) -> None:
    """Affiche une question qui retient l'outil, ou la retire (None) : une session ouverte dépend de sa réponse."""
    _send("question", question=name and {"name": name, **details})


def ask_now(name: str, timeout: float, **details) -> dict:
    waiting(name, **details)
    if not channel.poll(timeout):
        raise RuntimeError(f"Pas de réponse en {timeout / 60:.0f} min.")
    return channel.recv()


def _send(kind: str, **content) -> None:
    if channel:
        channel.send({"kind": kind, **content})
