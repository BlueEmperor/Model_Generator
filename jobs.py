"""La file des objets à calculer, et le calcul en cours. Un seul à la fois : deux partageraient la session Colab et l'onglet Flow."""

import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from multiprocessing import Pipe
from pathlib import Path

import config
import pipeline
import projects
import settings
from state import card, title

PIPELINE = [sys.executable, "-m", "pipeline"]
STOP_MAX_WAIT_S = 180  # rendre le GPU prend une dizaine de secondes


class Job:
    """Un objet, dans un processus à part : jusqu'au bout, ou jusqu'à ce qu'il attende l'utilisateur."""

    def __init__(self, asset: Path, queue: Queue):
        self.asset, self.queue = asset, queue
        self.running, self.stopped = True, False
        self.settled = False  # il attend l'utilisateur, seul son processus reste à fermer
        self.step, self.task, self.question = None, 0, None  # `question` : celle qui retient la place (Drive, connexion à Flow)
        self.latest, self.problems = "Démarrage", {}  # le dernier message, et le dernier de chaque niveau
        self.started, self.ended = time.time(), None
        self.finished = threading.Event()
        self.channel, theirs = Pipe()
        # Sa propre session : « Arrêter » atteint aussi les programmes qu'il a lancés, et le CLI Colab n'y trouve pas de terminal.
        self.process = subprocess.Popen(
            [*PIPELINE, str(theirs.fileno()), str(asset)],
            cwd=config.ROOT, stdin=subprocess.DEVNULL, pass_fds=[theirs.fileno()], start_new_session=True,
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
        code = self.process.wait()
        if code not in (0, 1) and not self.stopped:  # 1 : l'erreur a déjà été racontée
            self.record("Pipeline", f"La pipeline s'est arrêtée brutalement (code {code}), voir le terminal", "error")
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
            case "hold":
                self.queue.hold()

    def _settle(self) -> None:
        self.settled = True
        self.queue.leave(self.asset)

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
        if self.running and not self.stopped and not self.settled:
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
    """L'ordre est sur le disque, le calcul en cours en tête : coupé par un redémarrage, il y est encore.

    Rien ne part sans l'accord de l'utilisateur, donné en mémoire seulement : après un redémarrage, la file attend.
    """

    def __init__(self):
        self.lock = threading.Lock()  # un ordre, ou un départ, à la fois
        self.names = projects.queue()  # remplacée, jamais modifiée : la page la lit pendant ce temps
        self.allowed = set()
        self.job = None  # le calcul en cours, ou le dernier
        self.closing = False
        self.events = deque(maxlen=500)  # du plus récent au plus ancien

    def record(self, asset: Path, tool: str, text: str, level: str | None = None) -> None:
        self.events.appendleft({"time": time.strftime("%H:%M:%S"), "tool": tool, "text": text, "asset": asset.name, "level": level})

    # --- Ce que la page montre ---

    def active(self) -> Path | None:
        """L'objet qui calcule."""
        job = self.job
        return job.asset if job and job.running and not job.settled else None

    def waiting(self) -> list[str]:
        """Les suivants, dans l'ordre."""
        job = self.job
        return [name for name in self.names if not (job and job.running and name == job.asset.name)]

    def reason(self, name: str) -> str:
        if name not in self.allowed:
            return "File en pause"
        return f"Attend la fin de « {title(active)} »" if (active := self.active()) else "Va démarrer"

    def question(self, asset: Path) -> dict | None:
        return self.job.question if asset == self.active() else card(asset).get("question")

    # --- Les ordres, sous `lock` ---

    def add(self, asset: Path, first: bool = False) -> None:
        """Demande une nouvelle exécution : dès maintenant, tout ce qui visait la précédente est refusé."""
        if self.job and self.job.running and self.job.asset == asset:  # son processus finit de se fermer
            self.job.wait()
        with projects.writing:
            projects.update(asset, run=card(asset)["run"] + 1, question=None)
            if first or asset.name not in self.names:
                others = [name for name in self.names if name != asset.name]
                place = int(bool(self.active())) if first else len(others)  # juste après le calcul en cours, ou à la fin
                self._write([*others[:place], asset.name, *others[place:]])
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
        self.allowed.update(self.waiting())
        self.advance()

    def hold(self) -> None:
        self.allowed.clear()

    def close(self) -> None:
        """Le serveur s'en va : le calcul est arrêté proprement et garde sa place."""
        with self.lock:
            self.closing = True
        if job := self.job:
            job.interrupt()
            job.wait()

    def advance(self) -> None:
        """Lance le premier objet autorisé, si la place est libre."""
        while not self.closing and not (self.job and self.job.running):
            if not (name := next((name for name in self.names if name in self.allowed), None)):
                return
            self.allowed.discard(name)
            try:
                asset = projects.find(name)
            except ValueError:  # son projet a changé de place : il attend dans la file qu'on le rouvre
                continue
            try:
                pipeline.prepare(asset)
                projects.update(asset, failed=None)
                with projects.writing:
                    self._write([name, *(other for other in self.names if other != name)])
                self.job = Job(asset, self)
            except (OSError, ValueError, KeyError) as error:  # les suivants gardent leur chance
                self.record(asset, "Pipeline", str(error), "error")
                self.leave(asset, str(error))

    # --- La fin d'un calcul ---

    def end(self, job: Job) -> None:
        """Appelé par le fil qui l'écoutait, sans `lock` : l'ordre qui a demandé l'arrêt l'attend peut-être."""
        if not job.settled and not (self.closing and job.stopped):
            self.leave(job.asset, None if job.stopped else job.failure())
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
