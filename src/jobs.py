"""La file des objets à calculer, et les calculs en cours. Chaque outil n'en sert que quelques-uns à la fois (config.PARALLEL)."""

import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from contextlib import suppress
from multiprocessing import Pipe
from pathlib import Path

import config
import pipeline
import projects
import settings
from services import colab, flux
from state import card, title

PIPELINE = [sys.executable, "-m", "pipeline"]
STOP_MAX_WAIT_S = 480  # une dizaine de secondes d'habitude, mais Google peut en mettre 300 à répondre, puis il faut rendre le GPU
GPU = "Colab"  # l'outil qui loue un GPU
LOCAL_GPU = "GPU local"  # celui qui se sert de la carte de cette machine
GPU_UNSURE = "Google ne confirme pas que le GPU Colab est rendu : il tourne peut-être encore. Aucun autre ne sera demandé avant ta vérification, sur Colab, dans « Gérer les sessions »."


class Job:
    """Un objet et l'outil dont il se sert, dans un processus à part : jusqu'à ce qu'il lui en faille un autre, ou qu'il attende l'utilisateur."""

    def __init__(self, asset: Path, tool: str, queue: Queue):
        self.asset, self.tool, self.queue = asset, tool, queue
        self.running, self.stopped = True, False
        self.settled = False  # il attend l'utilisateur ou un autre outil, seul son processus reste à fermer
        self.deciding = threading.Lock()  # un arrêt demandé juste avant un changement d'outil doit l'empêcher
        self.step, self.task, self.question = None, 0, None  # `question` : celle qui retient l'outil (Drive, connexion à Flow)
        self.latest, self.problems = "Démarrage", {}  # le dernier message, et le dernier de chaque niveau
        self.started, self.ended = time.time(), None
        self.finished = threading.Event()
        self.channel, theirs = Pipe()
        # Sa propre session : « Arrêter » atteint aussi les programmes qu'il a lancés, et le CLI Colab n'y trouve pas de terminal.
        self.process = subprocess.Popen(
            [*PIPELINE, str(theirs.fileno()), str(asset)],
            cwd=config.CODE, stdin=subprocess.DEVNULL, pass_fds=[theirs.fileno()], start_new_session=True,
        )
        theirs.close()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        while True:
            try:
                message = self.channel.recv()
            except (EOFError, OSError):
                break
            try:
                self._hear(**message)
            except (OSError, ValueError, KeyError) as error:  # le travail continue, et ce fil doit l'écouter
                self.record("Pipeline", f"Fiche de l'objet non enregistrée : {error}", "warning")
        with suppress(ChildProcessError, ProcessLookupError):
            os.waitid(os.P_PID, self.process.pid, os.WEXITED | os.WNOWAIT)  # finie, mais son numéro reste pris : personne d'autre ne peut l'avoir
            os.killpg(self.process.pid, signal.SIGKILL)  # ce qu'une coupure brutale a laissé tourner
        code = self.process.wait()
        if code not in (0, 1) and not self.stopped:  # 1 : l'erreur a déjà été racontée
            self.record("Pipeline", f"La pipeline s'est arrêtée brutalement (code {code}), voir le terminal", "error")
        if self.tool == GPU and not self.queue.free_gpu():  # avant `end` : jusque-là, l'objet se montre en cours d'arrêt et garde Colab
            self.record(GPU, GPU_UNSURE, "warning")
        self.queue.end(self)

    def _hear(self, kind: str, **content) -> None:
        match kind:
            case "event":
                self.record(content["tool"], content["text"], content["level"])
            case "step":
                self.step, self.task = content["name"], 0
                settings.started(self.asset, self.step)
            case "task":
                self.task = content["number"]
            case "question":
                self.question = content["question"]
            case "ask":
                projects.update(self.asset, question=content["question"] | {"step": pipeline.current(self.asset)}, answer=None)
                self._settle()
            case "pause":
                self._settle()
            case "relay":
                with self.deciding:
                    if not self.stopped:
                        self.queue.allowed.add(self.asset.name)  # il garde sa place dans la file, devant ceux qui n'ont pas commencé
                        self.settled = True

    def _settle(self) -> None:
        self.queue.leave(self.asset)
        self.settled = True

    def record(self, tool: str, text: str, level: str | None = None) -> None:
        self.latest = self.problems[level] = text
        self.queue.record(self.asset, tool, text, level)

    def failure(self) -> str:
        return self.problems.get("error") or self.problems.get("warning") or "L’étape n’est pas allée au bout, sans dire pourquoi. Le terminal en dit peut-être plus."

    def answer(self, name: str, content: dict) -> None:
        question = self.question  # le fil qui écoute la pipeline peut la retirer entre deux lignes
        if not question or question["name"] != name:
            raise ValueError("Cette question n'attend plus de réponse.")
        self.question = None  # un second clic ne doit pas répondre à la question suivante
        self.channel.send(content)

    def interrupt(self) -> None:
        """Comme Ctrl+C : la pipeline rend le GPU avant de finir. Jamais SIGTERM, qui sauterait cette étape."""
        with self.deciding:
            if not self.running or self.stopped or self.settled:
                return
            self.stopped = True
        self.record("Pipeline", "Arrêt demandé")
        try:
            os.killpg(self.process.pid, signal.SIGINT)
        except ProcessLookupError:  # elle vient de finir
            pass

    def wait(self) -> None:
        if not self.finished.wait(STOP_MAX_WAIT_S):
            raise ValueError("La pipeline ne s'arrête pas. Vérifie sur Colab que le GPU est bien rendu.")


class Queue:
    """L'ordre est sur le disque, les calculs en cours en tête : coupés par un redémarrage, ils y sont encore.

    Rien ne part sans l'accord de l'utilisateur, donné en mémoire seulement : après un redémarrage, la file attend.
    """

    def __init__(self):
        self.lock = threading.Lock()  # un ordre, ou un départ, à la fois
        self.names = projects.queue()  # remplacée, jamais modifiée : la page la lit pendant ce temps
        self.allowed = set()
        self.held = None  # l'outil dont plus personne ne doit se servir avant une vérification de l'utilisateur
        self.checking = None  # le fil qui cherche un GPU resté loué ; personne n'en demande un autre pendant ce temps
        self.jobs = {}  # le calcul en cours de chaque objet, ou son dernier
        self.closing = False
        self.events = deque(maxlen=500)  # du plus récent au plus ancien

    def record(self, asset: Path, tool: str, text: str, level: str | None = None) -> None:
        self.events.appendleft({"time": time.strftime("%H:%M:%S"), "tool": tool, "text": text, "asset": asset.name, "level": level})

    # --- Ce que la page montre ---

    def running(self, name: str) -> Job | None:
        """Le calcul en cours de cet objet."""
        job = self.jobs.get(name)
        return job if job and job.running and not job.settled else None

    def active(self) -> list[Path]:
        """Les objets qui calculent."""
        return [job.asset for name, job in list(self.jobs.items()) if self.running(name)]

    def waiting(self) -> list[str]:
        """Les suivants, dans l'ordre."""
        return [name for name in self.names if not self.running(name)]

    def paused(self, asset: Path) -> bool:
        """Vrai s'il lui faut l'accord de l'utilisateur, et pas seulement son tour."""
        return asset.name not in self.allowed or self._held(asset)

    def reason(self, asset: Path) -> str:
        if asset.name not in self.allowed:
            return "File en pause"
        if self._moving(asset):
            return "Projet en cours de déplacement"
        if self._held(asset):
            return f"{self.held} en pause, à vérifier"
        tool = pipeline.tool(asset)
        if tool == GPU and self.checking:
            return "Vérification du GPU précédent"
        users = self._users(tool)
        return f"{tool} occupé par {', '.join(f'« {title(user)} »' for user in users)}" if len(users) >= config.PARALLEL[tool] else "Va démarrer"

    def question(self, asset: Path) -> dict | None:
        return job.question if (job := self.running(asset.name)) else card(asset).get("question")

    def load(self, model: str) -> None:
        """Charge un modèle du flux, sauf si un objet calcule sur la carte. Sous `lock`."""
        if self._users(LOCAL_GPU):
            raise ValueError(flux.BUSY)
        flux.load(model)

    def _held(self, asset: Path) -> bool:
        try:
            return self.held is not None and pipeline.tool(asset) == self.held
        except (OSError, ValueError, KeyError):  # un fichier abîmé, que snapshot.py signale
            return False

    def _moving(self, asset: Path) -> bool:
        return any(asset.is_relative_to(root) for id, root in projects.known().items() if id in projects.moving)

    def _users(self, tool: str) -> list[Path]:
        """Ceux qui occupent cet outil, jusqu'à la fermeture de leur processus."""
        return [job.asset for job in list(self.jobs.values()) if job.running and job.tool == tool]

    # --- Les ordres, sous `lock` ---

    def add(self, asset: Path, first: bool = False, question: dict | None = None) -> None:
        """Demande une nouvelle exécution : dès maintenant, tout ce qui visait la précédente est refusé. `question` : celle qui attendra encore après."""
        if (job := self.jobs.get(asset.name)) and job.running:  # son processus finit de se fermer
            job.wait()
        if self._held(asset):  # l'utilisateur relance lui-même un objet sur cet outil : il a vérifié
            self._verified()
        with projects.writing:
            projects.update(asset, run=card(asset)["run"] + 1, question=question)
            if first or asset.name not in self.names:
                others = [name for name in self.names if name != asset.name]
                before = [name for name in others if self.running(name)] if first else others  # juste après les calculs en cours, ou à la fin
                self._write([*before, asset.name, *(name for name in others if name not in before)])
        self.allowed.add(asset.name)
        self.advance()

    def move(self, asset: Path, before: str | None) -> None:
        with projects.writing:
            order = [name for name in self.waiting() if name != asset.name]
            if asset.name not in self.waiting() or before not in (None, *order):
                raise ValueError("La file a changé. Vérifie l'ordre, puis recommence.")
            order.insert(order.index(before) if before else len(order), asset.name)
            self._write([name for name in self.names if name not in order] + order)

    def remove(self, asset: Path) -> None:
        if asset.name not in self.waiting():
            raise ValueError("Cet objet n'est plus en file.")
        self.allowed.discard(asset.name)
        self._write_without(asset)

    def resume(self) -> None:
        self._verified()
        self.allowed.update(self.waiting())
        self.advance()

    def _verified(self) -> None:
        """L'utilisateur a regardé sur Colab : le GPU perdu de vue ne compte plus."""
        if self.held:
            config.GPU_FILE.unlink(missing_ok=True)
            self.held = None

    def close(self) -> None:
        """Le serveur s'en va : les calculs sont arrêtés proprement, tous en même temps, et gardent leur place."""
        with self.lock:
            self.closing = True
        for job in self.jobs.values():
            job.interrupt()
        for job in self.jobs.values():
            try:
                job.wait()
            except ValueError as error:  # les autres doivent finir aussi
                print(error, flush=True)
        if self.checking:
            self.checking.join()

    def advance(self) -> None:
        """Dans l'ordre de la file, lance chaque objet autorisé dont l'outil est libre."""
        reserved = []  # les outils promis à un objet dont le processus précédent se ferme encore : un suivant prendrait son tour
        for name in [] if self.closing else self.names:
            if name not in self.allowed:
                continue
            try:
                asset = projects.find(name)
            except ValueError:  # son projet a changé de place : il attend dans la file qu'on le rouvre
                self.allowed.discard(name)
                continue
            if self._moving(asset):
                continue
            try:
                tool = pipeline.tool(asset)
                if tool is None:  # terminé juste avant une coupure brutale
                    self.leave(asset)
                    continue
                if tool == self.held or tool == GPU and self.checking or len(self._users(tool)) + reserved.count(tool) >= config.PARALLEL[tool]:
                    continue
                if name in self.jobs and self.jobs[name].running:
                    reserved.append(tool)
                    continue
                self.allowed.discard(name)
                pipeline.prepare(asset)
                projects.update(asset, failed=None)
                if tool == LOCAL_GPU:
                    flux.stop(flux.BUSY)  # les deux ne tiennent pas ensemble sur la carte
                with projects.writing:
                    ahead = [other for other in self.names if other == name or self.running(other)]
                    self._write([*ahead, *(other for other in self.names if other not in ahead)])
                self.jobs[name] = Job(asset, tool, self)
            except (OSError, ValueError, KeyError) as error:  # les suivants gardent leur chance
                self.allowed.discard(name)
                self.record(asset, "Pipeline", str(error), "error")
                self.leave(asset, str(error))

    # --- Le GPU Colab ---

    def check_gpu(self) -> None:
        """Au lancement du serveur : rend le GPU qu'une coupure brutale a pu laisser loué."""
        if config.GPU_FILE.is_file():
            self.checking = threading.Thread(target=self._check_gpu)
            self.checking.start()

    def _check_gpu(self) -> None:
        self.free_gpu()
        with self.lock:
            self.checking = None
            self.advance()

    def free_gpu(self) -> bool:
        """Rend le GPU si son calcul ne l'a pas fait. Sans confirmation de Google, met Colab en pause et rend faux."""
        if not config.GPU_FILE.is_file() or colab.release():
            return True
        self.held = GPU
        return False

    # --- La fin d'un calcul ---

    def end(self, job: Job) -> None:
        """Appelé par le fil qui l'écoutait, sans `lock` : l'ordre qui a demandé l'arrêt l'attend peut-être."""
        if not job.settled and not (self.closing and job.stopped):
            self.leave(job.asset, job.failure() if not job.stopped else GPU_UNSURE if job.tool == self.held else None)
        job.question, job.ended, job.running = None, time.time(), False
        job.finished.set()
        with self.lock:
            self.advance()

    def leave(self, asset: Path, failure: str | None = None) -> None:
        """L'objet quitte la file. Un échec reste dans sa fiche jusqu'à ce qu'il reparte."""
        try:
            self._write_without(asset)
            if failure and (step := pipeline.current(asset)) is not None:
                projects.update(asset, failed={"step": step, "message": failure})
        except (OSError, ValueError, KeyError) as error:
            self.record(asset, "Pipeline", f"Fiche de l'objet non enregistrée : {error}", "error")

    def _write_without(self, asset: Path) -> None:
        with projects.writing:
            self._write([name for name in self.names if name != asset.name])

    def _write(self, names: list[str]) -> None:
        projects.write_queue(names)
        self.names = names
