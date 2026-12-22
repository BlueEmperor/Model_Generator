"""La VM Colab est rendue quoi qu'il arrive, avec un faux CLI : uv run python -m unittest tests.test_colab"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from multiprocessing import Pipe
from pathlib import Path

import config

# Comme le vrai : la VM est louée avant que son nom soit noté, et l'accord Drive se lit sur stdin faute de terminal.
CLI = '''
import json, os, subprocess, sys, time
folder, command = os.path.dirname(__file__), sys.argv[1]
settings = json.load(open(folder + "/reglages.json"))
def has(name): return os.path.exists(f"{folder}/{name}")
def put(name): open(f"{folder}/{name}", "a").write("x")
if command == "new":
    print(sys.argv[-1], os.environ["COLAB_CLI_ASSIGN_RETRIES"], file=open(folder + "/demandes", "a"))
    if settings["refus"]:
        settings["refus"] -= 1; json.dump(settings, open(folder + "/reglages.json", "w"))
        put("new"); sys.exit("[colab] " + settings["message"])
    put("louee"); put("new"); time.sleep(settings["new"]); put("nom")
elif command == "stop" and has("nom"):
    put("stop"); time.sleep(settings["stop"]); os.remove(folder + "/nom"); os.remove(folder + "/louee")
elif command == "drivemount":
    print("Connecting to https://colab.research.google.com...\\n\\nhttps://accounts.google.com/x\\n", flush=True)
    if settings["navigateur"]: subprocess.Popen(["sleep", "15"], start_new_session=True)
    try: open("/dev/tty").readline()
    except OSError:
        if sys.stdin.readline() == "\\n": put("accord")
elif command == "exec":
    preparation = "Drive non monté" in sys.stdin.read()
    if preparation and (not has("accord") or os.path.getsize(folder + "/accord") < settings["accords"]): sys.exit(1)
    if not preparation: put("calcul"); time.sleep(settings["calcul"])
'''
PIPELINE = '''
import signal, sys
signal.signal(signal.SIGINT, signal.default_int_handler)  # comme pipeline.py : ignoré si les tests tournent en arrière-plan
sys.path.insert(0, {root!r})
from multiprocessing.connection import Connection
import config, link
from services import colab
config.COLAB_CLI = [sys.executable, {cli!r}]
colab.DRIVE_MAX_WAIT_S = 3
config.GPU_RETRY_S = 0
link.channel = Connection(int(sys.argv[1]))
colab.run_notebook(config.COLAB_NOTEBOOK, {{}}, "/x", {{}}, ["L4", "A100"])
'''


class Colab(unittest.TestCase):
    def run_pipeline(self, answers=True, stop_at=None, **settings):
        """Rend (code de sortie, nombre de questions, durée). `stop_at` : « Arrêter » dès que le CLI en est là."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = folder = Path(temporary.name)
        (folder / "cli.py").write_text(CLI)
        (folder / "reglages.json").write_text(json.dumps({"new": 0, "stop": 0, "calcul": 0, "accords": 1, "navigateur": False, "refus": 0, "message": "Backend returned HTTP 503"} | settings))
        ours, theirs = Pipe()
        started = time.monotonic()
        process = subprocess.Popen(
            [sys.executable, "-c", PIPELINE.format(root=str(config.ROOT), cli=str(folder / "cli.py")), str(theirs.fileno())],
            pass_fds=[theirs.fileno()], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        theirs.close()
        questions, self.held = 0, False
        while True:
            if stop_at and (folder / stop_at).exists():
                os.killpg(process.pid, signal.SIGINT)
                stop_at = None
            try:
                if ours.poll(0.02):
                    message = ours.recv()
                    self.held |= message["kind"] == "hold"
                    if message["kind"] == "question" and message["question"]:
                        self.assertEqual(message["question"]["url"], "https://accounts.google.com/x")
                        questions += 1
                        if answers:
                            ours.send({})
            except EOFError:
                break
        code = process.wait()
        self.assertTrue((folder / "new").exists())
        self.assertFalse((folder / "louee").exists(), "la VM tourne encore")
        return code, questions, time.monotonic() - started

    def test_accord(self):
        self.assertEqual(self.run_pipeline()[:2], (0, 1))
        self.assertFalse(self.held)

    def test_gpu_occupes(self):
        """L4 et A100 sont demandés à tour de rôle, une fois chacun."""
        self.assertEqual(self.run_pipeline(refus=2)[0], 0)
        self.assertEqual((self.folder / "demandes").read_text().splitlines(), ["L4 0", "A100 0", "L4 0"])

    def test_gpu_sans_reponse(self):
        """Une VM est peut-être louée : ne pas en demander une autre."""
        self.assertEqual(self.run_pipeline(refus=1, message="Allocation request for L4 timed out.")[0], 1)
        self.assertTrue(self.held)  # ni par l'objet suivant de la file
        self.assertEqual((self.folder / "demandes").read_text().splitlines(), ["L4 0"])

    def test_clic_trop_tot(self):
        self.assertEqual(self.run_pipeline(accords=2)[:2], (0, 2))

    def test_drive_refuse(self):
        self.assertEqual(self.run_pipeline(accords=9)[:2], (1, 3))

    def test_sans_reponse(self):
        self.assertEqual(self.run_pipeline(answers=False)[:2], (1, 1))

    def test_navigateur_ouvert_par_le_cli(self):
        """Il garde la sortie du CLI ouverte : il ne faut pas attendre qu'on le ferme."""
        code, _, duration = self.run_pipeline(navigateur=True)
        self.assertEqual(code, 0)
        self.assertLess(duration, 12)

    def test_arret_pendant_la_location(self):
        self.assertNotEqual(self.run_pipeline(stop_at="new", new=1)[0], 0)

    def test_arret_pendant_le_calcul(self):
        self.assertNotEqual(self.run_pipeline(stop_at="calcul", calcul=30)[0], 0)

    def test_arret_pendant_que_la_vm_est_rendue(self):
        self.run_pipeline(stop_at="stop", stop=1)


if __name__ == "__main__":
    unittest.main()
