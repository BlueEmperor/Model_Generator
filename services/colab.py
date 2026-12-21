"""Exécution d'un notebook sur une VM GPU Colab, via le CLI officiel google-colab-cli."""

import json
import subprocess
import time
from pathlib import Path

import config

SESSION = "model-generator"
RELEASE_MAX_WAIT_S = 3600  # temps laissé au notebook pour finir seul si la connexion a coupé


def _colab(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run([*config.COLAB_CLI, *args], text=True, **kwargs)


def run_notebook(notebook: Path, uploads: dict[Path, str], drive_check: str, variables: dict) -> None:
    """Loue un GPU, monte Drive, envoie `uploads` {local: distant}, exécute le notebook, puis rend la VM.

    `variables` : variables Python définies avant la première cellule.
    `drive_check` : un dossier qui doit exister sur le Drive monté (sinon mauvais compte Google).
    """
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    code = "".join(f"{name} = {value!r}\n" for name, value in variables.items())
    code += "\n\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    prepare = "import os\n" + "".join(
        f"os.makedirs({str(Path(remote).parent)!r}, exist_ok=True)\n" for remote in uploads.values()
    ) + f"assert os.path.isdir({drive_check!r}), 'Drive non monté, ou compte Google différent de rclone'\n"

    _new_gpu_session()
    try:
        print("[COLAB] Montage de Drive : valide l'autorisation dans le navigateur si elle est demandée.")
        _colab("drivemount", "-s", SESSION, timeout=300)
        # timeout : après « Connection was lost », le CLI reste bloqué sans rendre la main
        if _colab("exec", "-s", SESSION, input=prepare, timeout=300).returncode != 0:  # drivemount renvoie 0 même en échec
            raise RuntimeError("Préparation de la VM impossible (voir l'erreur ci-dessus).")
        for local, remote in uploads.items():
            _colab("upload", "-s", SESSION, str(local), remote, check=True, capture_output=True)
        _colab("exec", "-s", SESSION, "--timeout", "1800", input=code)
        _wait_released()
    finally:
        _colab("stop", "-s", SESSION, capture_output=True)


def _new_gpu_session() -> None:
    _colab("stop", "-s", SESSION, capture_output=True)  # VM restée d'une exécution interrompue
    gpus = list(config.COLAB_GPUS)
    deadline = time.monotonic() + config.GPU_MAX_WAIT_S
    while True:
        for gpu in list(gpus):
            print(f"[COLAB] {time.strftime('%H:%M')} demande d'un GPU {gpu}...", flush=True)
            result = _colab("new", "-s", SESSION, "--gpu", gpu, capture_output=True)
            output = result.stdout + result.stderr
            print(output, end="")
            if result.returncode == 0:
                return
            if "Backend rejected accelerator" in output:
                gpus.remove(gpu)
        if not gpus:
            raise RuntimeError("Aucun des GPU demandés n'est accessible à ce compte Colab.")
        if time.monotonic() + config.GPU_RETRY_S > deadline:
            raise RuntimeError(f"Aucun GPU libre après {config.GPU_MAX_WAIT_S // 60} min d'attente.")
        print(f"[COLAB] Aucun GPU libre, nouvel essai dans {config.GPU_RETRY_S // 60} min.")
        time.sleep(config.GPU_RETRY_S)


def _wait_released() -> None:
    """Le notebook rend la VM lui-même à la fin ; si la connexion a coupé, il continue sans nous."""
    deadline = time.monotonic() + RELEASE_MAX_WAIT_S
    while time.monotonic() < deadline:
        result = _colab("sessions", capture_output=True)
        if result.returncode == 0 and SESSION not in result.stdout + result.stderr:
            return
        print("[COLAB] Le notebook tourne encore sur la VM, nouvelle vérification dans 1 min.", flush=True)
        time.sleep(60)
    print(f"[COLAB] VM toujours active après {RELEASE_MAX_WAIT_S // 60} min : arrêt forcé.")
