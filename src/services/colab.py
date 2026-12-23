"""Exécution d'un notebook sur une VM GPU Colab, via le CLI officiel google-colab-cli."""

import json
import os
import signal
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import config
import link

SESSION = "model-generator"
REQUEST_MAX_WAIT_S = 300  # réponse de Google à une demande de GPU
EVENT_EVERY_S = 300  # entre deux rappels qu'aucun GPU n'est libre
DRIVE_MAX_WAIT_S = 300  # le GPU est loué pendant que l'accord est attendu
RELEASE_MAX_WAIT_S = 3600  # temps laissé au notebook pour finir seul si la connexion a coupé
STOP_MAX_WAIT_S = 60  # rendre la VM prend une dizaine de secondes
# Ce que dit config.GPU_FILE, qui existe tant qu'un GPU est peut-être loué : il survit à une coupure brutale.
REQUESTED = "demandé"  # Google n'a pas répondu : une VM peut exister sans que le CLI connaisse son nom
RENTED = "loué"


def _colab(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run([*config.COLAB_CLI, *args], text=True, **kwargs)


@contextmanager
def _uninterrupted():
    """« Arrêter » attend la fin du bloc. Un CLI coupé pendant qu'il loue ou rend la VM la laisserait tourner, et facturer.

    La commande lancée dedans doit avoir sa propre session : l'interruption vise tout le groupe de la pipeline.
    """
    asked = []
    previous = signal.signal(signal.SIGINT, lambda *_: asked.append(True))
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)
    if asked:
        raise KeyboardInterrupt


def release() -> bool:
    """Rend la VM. Faux si Google ne l'a pas confirmé : elle tourne peut-être encore, et config.GPU_FILE reste."""
    unnamed = config.GPU_FILE.is_file() and config.GPU_FILE.read_text() == REQUESTED
    try:
        result = _colab("stop", "-s", SESSION, stdin=subprocess.DEVNULL, capture_output=True, start_new_session=True, timeout=STOP_MAX_WAIT_S)
    except (subprocess.TimeoutExpired, OSError):
        return False
    # Le CLI répond « not found » quand Google ne liste plus la VM, mais aussi quand il n'a jamais su son nom.
    if result.returncode != 0 and (unnamed or f"Session '{SESSION}' not found" not in result.stdout + result.stderr):
        return False
    config.GPU_FILE.unlink(missing_ok=True)
    return True


def _release() -> bool:
    with _uninterrupted():
        return release()


def _note(state: str) -> None:
    config.GPU_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.GPU_FILE.write_text(state)


def run_notebook(notebook: Path, uploads: dict[Path, str], drive_check: str, variables: dict, gpus: list[str]) -> None:
    """Loue un des `gpus`, par ordre de préférence, monte Drive, envoie `uploads` {local: distant}, exécute le notebook, puis rend la VM.

    `variables` : variables Python définies avant la première cellule.
    `drive_check` : un dossier qui doit exister sur le Drive monté (sinon mauvais compte Google).
    """
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    code = "".join(f"{name} = {value!r}\n" for name, value in variables.items())
    code += "\n\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")
    prepare = "import os\n" + "".join(
        f"os.makedirs({str(Path(remote).parent)!r}, exist_ok=True)\n" for remote in uploads.values()
    ) + f"assert os.path.isdir({drive_check!r}), 'Drive non monté, ou compte Google différent de rclone'\n"

    try:
        link.task(1)
        _new_gpu_session(gpus)
        link.task(2)
        for _ in range(3):  # un clic trop tôt ou un mauvais compte Google se corrige sans rendre le GPU
            _mount_drive()
            # timeout : après « Connection was lost », le CLI reste bloqué sans rendre la main
            if _colab("exec", "-s", SESSION, input=prepare, timeout=300).returncode == 0:  # drivemount renvoie 0 même en échec
                break
            link.event("Colab", "Drive inaccessible : accord absent, ou compte Google différent de celui de rclone", level="warning")
        else:
            raise RuntimeError("Préparation de la VM impossible : Drive est resté inaccessible.")
        link.task(3)
        link.event("Colab", "TRELLIS.2 calcule")
        for local, remote in uploads.items():
            _colab("upload", "-s", SESSION, str(local), remote, check=True, capture_output=True)
        _colab("exec", "-s", SESSION, "--timeout", "1800", input=code)
        _wait_released()
    finally:
        _release()  # sans confirmation, jobs.py réessaie, puis met Colab en pause


def _mount_drive() -> None:
    """Le CLI affiche un lien Google seul sur sa ligne, puis attend Entrée : sur stdin, car sa session n'a pas de terminal."""
    process = subprocess.Popen(
        [*config.COLAB_CLI, "drivemount", "-s", SESSION],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )

    def kill() -> None:  # tout le groupe : uvx lance le CLI dans un autre processus
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    watchdog = threading.Timer(DRIVE_MAX_WAIT_S + 300, kill)
    watchdog.start()
    try:
        for line in process.stdout:
            print(line, end="", flush=True)
            if line.startswith("https://"):
                link.ask_now("drive", DRIVE_MAX_WAIT_S, url=line.strip())
                process.stdin.write("\n")
                process.stdin.flush()
                break  # sans attendre la fin de la sortie : le navigateur ouvert par le CLI peut la garder ouverte
        process.wait()
    finally:
        watchdog.cancel()
        kill()
        process.wait()


def _new_gpu_session(gpus: list[str]) -> None:
    """Demande chaque GPU à tour de rôle jusqu'à en obtenir un."""
    if not _release():  # VM restée d'une exécution interrompue
        raise RuntimeError("Google ne confirme pas que le GPU précédent est rendu : aucun autre n'est demandé. Vérifie ta connexion, puis réessaie.")
    gpus = list(gpus)
    # Une seule demande à la fois : sinon le CLI insiste plus d'une minute sur le même GPU avant de répondre non.
    env = os.environ | {"COLAB_CLI_ASSIGN_RETRIES": "0", "COLAB_CLI_REQUEST_TIMEOUT": str(REQUEST_MAX_WAIT_S)}
    deadline = time.monotonic() + config.GPU_MAX_WAIT_S
    link.event("Colab", f"Demande d'un GPU : {' puis '.join(gpus)}")
    next_event = 0
    while True:
        for gpu in list(gpus):
            with _uninterrupted():  # le CLI ne note le nom de la VM qu'après l'avoir louée
                _note(REQUESTED)
                result = _colab("new", "-s", SESSION, "--gpu", gpu, env=env, stdin=subprocess.DEVNULL, capture_output=True, start_new_session=True)
                output = result.stdout + result.stderr
                if result.returncode == 0:
                    _note(RENTED)
                elif "timed out" not in output:  # un refus : rien n'est loué
                    config.GPU_FILE.unlink(missing_ok=True)
            print(output, end="")
            if result.returncode == 0:
                link.event("Colab", f"GPU {gpu} obtenu")
                return
            if "authorization code" in output:
                raise RuntimeError("Le CLI Colab n'est plus connecté à Google : lance-le une fois dans un terminal (`uvx --from google-colab-cli colab sessions`).")
            if "timed out" in output:  # la VM est peut-être louée, sous un nom que le CLI n'a pas noté : GPU_FILE reste, et jobs.py met Colab en pause
                raise RuntimeError("Google n'a pas répondu à la demande de GPU. Vérifie sur https://colab.research.google.com/ (Gérer les sessions) qu'aucun GPU ne tourne, puis reprends.")
            if "Backend rejected accelerator" in output:
                gpus.remove(gpu)
        if not gpus:
            raise RuntimeError("Aucun des GPU demandés n'est accessible à ce compte Colab.")
        if time.monotonic() + config.GPU_RETRY_S > deadline:
            raise RuntimeError(f"Aucun GPU libre après {config.GPU_MAX_WAIT_S // 60} min d'attente.")
        if time.monotonic() >= next_event:  # un tour dure parfois quelques secondes : ne pas noyer les autres messages
            next_event = time.monotonic() + EVENT_EVERY_S
            link.event("Colab", f"Pas de GPU libre, les demandes continuent. Colab répond : {(output.strip() or 'rien').splitlines()[-1][:200]}", level="warning")
        time.sleep(config.GPU_RETRY_S)


def _wait_released() -> None:
    """Le notebook rend la VM lui-même à la fin ; si la connexion a coupé, il continue sans nous."""
    deadline = time.monotonic() + RELEASE_MAX_WAIT_S
    while time.monotonic() < deadline:
        result = _colab("sessions", capture_output=True)
        if result.returncode == 0 and SESSION not in result.stdout + result.stderr:
            return
        link.event("Colab", "Connexion coupée, mais le notebook tourne encore : nouvelle vérification dans 1 min", level="warning")
        time.sleep(60)
    link.event("Colab", f"VM toujours active après {RELEASE_MAX_WAIT_S // 60} min : arrêt forcé", level="warning")
