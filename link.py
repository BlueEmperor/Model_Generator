"""Le seul lien entre la pipeline et l'interface : ce qu'elle raconte, et ce qu'elle demande à l'utilisateur."""

from multiprocessing.connection import Connection
from pathlib import Path

from state import title

channel: Connection | None = None  # vers server.py, posé par pipeline.py ; None quand une étape est lancée seule


def event(tool: str, text: str, asset: Path | None = None, level: str | None = None) -> None:
    """Une ligne du journal. `level` : "warning" ou "error"."""
    print(f"[{tool}] {f'{title(asset)} : ' if asset else ''}{text}", flush=True)
    _send("event", tool=tool, text=text, asset=asset and asset.name, level=level)


def step(name: str, assets: list[Path]) -> None:
    _send("step", name=name, assets=[asset.name for asset in assets])


def pause(asset: Path) -> None:
    """L'objet quitte ce lancement : l'étape suivante attend l'utilisateur."""
    _send("pause", asset=asset.name)


def task(number: int) -> None:
    """La tâche en cours du brut 3D : la seule étape dont l'avancement ne se lit pas dans les fichiers."""
    _send("task", number=number)


def waiting(name: str | None, asset: Path | None = None, **details) -> None:
    """Affiche une question, ou la retire (None). Sans objet, elle concerne tous ceux de l'étape."""
    _send("question", question=name and {"name": name, "asset": asset and asset.name, **details})


def ask(name: str, asset: Path | None = None, timeout: float | None = None, **details) -> dict:
    """Pose une question et attend la réponse de la page."""
    waiting(name, asset, **details)
    if not channel.poll(timeout):
        raise RuntimeError(f"Pas de réponse en {timeout / 60:.0f} min.")
    return channel.recv()


def _send(kind: str, **content) -> None:
    if channel:
        channel.send({"kind": kind, **content})
