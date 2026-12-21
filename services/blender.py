"""Exécution d'un script Blender sans fenêtre."""

import subprocess
from pathlib import Path

import config


def run(script: Path, *args: object) -> None:
    command = [config.BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script), "--", *map(str, args)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Blender a échoué sur {script.name} :\n{(result.stdout + result.stderr)[-2000:]}")
