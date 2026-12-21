"""Bac à sable des agents (bubblewrap) : le même mur autour de n'importe quel programme.

Le programme ne voit que le système, sans dossier personnel, et les chemins donnés. Tout le reste n'existe pas pour lui.
Le réseau reste ouvert : les agents en ont besoin pour joindre leur modèle.
"""

import os
import shutil
import subprocess
from pathlib import Path

HOME = Path("/tmp/agent")  # dossier personnel jetable, vide au départ
SYSTEM = [Path("/usr"), Path("/etc"), Path("/run/systemd/resolve")]  # le dernier : la résolution des noms de domaine
LINKS = ["/bin", "/sbin", "/lib", "/lib64"]  # raccourcis vers /usr


def run(command: list[str], cwd: Path, readable: list[Path], writable: list[Path], home: dict[Path, str] = {}, env: dict[str, str] = {}) -> int:
    """Lance `command` enfermé et rend son code de sortie. Sans bwrap, rien n'est lancé.

    `home` : ce qu'il trouve, modifiable, dans son dossier personnel jetable : {vrai chemin: nom sur place}.
    """
    program = Path(shutil.which(command[0]) or command[0]).resolve()
    wall = ["bwrap", "--unshare-all", "--share-net", "--die-with-parent", "--new-session", "--proc", "/proc", "--dev", "/dev"]
    for link in LINKS:
        wall += ["--symlink", os.readlink(link), link]
    wall += ["--tmpfs", "/tmp", "--dir", str(HOME)]  # vide, effacé à la fin ; ailleurs, écrire est refusé
    for path in [*SYSTEM, program.parent, *readable]:
        wall += ["--ro-bind", str(path), str(path)]
    for path in writable:
        wall += ["--bind", str(path), str(path)]
    for path, name in home.items():
        wall += ["--bind", str(path), str(HOME / name)]
    wall += ["--remount-ro", "/", "--chdir", str(cwd), "--", str(program), *command[1:]]
    clean = {"HOME": str(HOME), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": os.environ.get("TERM", "dumb")}
    return subprocess.run(wall, env=clean | env, stdin=subprocess.DEVNULL).returncode
