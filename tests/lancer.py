"""Tous les tests, plusieurs à la fois : uv run tests/lancer.py. Seulement certains : uv run tests/lancer.py colab test_file

N'affiche que les échecs et le total : la sortie est souvent lue par un agent, qui en paie chaque ligne.
Hors ligne : ni Flow, ni Colab, ni agent. Le contrôle de la reconstruction lance le vrai Blender, les pages un vrai Chrome.
"""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).parent
WORKERS = max(2, (os.cpu_count() or 4) * 3 // 4)  # les tests attendent souvent, mais Chrome et Blender calculent
DURATIONS = HERE / "__pycache__" / "durees.json"  # celles du passage précédent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE)]


def names(suite: unittest.TestSuite) -> list[str]:
    return [name for part in suite for name in (names(part) if isinstance(part, unittest.TestSuite) else [part.id()])]


def run(name: str) -> tuple[bool, float, str]:
    started, report = time.monotonic(), io.StringIO()
    with tempfile.TemporaryFile() as output:  # ce qu'écrivent les programmes lancés par le test : montré seulement s'il échoue
        for descriptor in (1, 2):
            os.dup2(output.fileno(), descriptor)
        result = unittest.TextTestRunner(report).run(unittest.defaultTestLoader.loadTestsFromName(name))
        sys.stdout.flush()
        output.seek(0)
        return result.wasSuccessful(), time.monotonic() - started, report.getvalue() + output.read().decode(errors="replace")[-3000:]


if __name__ == "__main__":
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as data:
        os.environ["MODEL_GENERATOR_DATA"] = data  # jamais les projets ni les réglages de l'utilisateur
        os.environ["OPENBLAS_NUM_THREADS"] = "1"  # sinon chaque processus lance un fil par cœur, dès l'import de numpy
        durations = json.loads(DURATIONS.read_text()) if DURATIONS.exists() else {}
        chosen = [name for file in HERE.glob("test_*.py") for name in names(unittest.defaultTestLoader.loadTestsFromName(file.stem)) if not sys.argv[1:] or any(word in name for word in sys.argv[1:])]
        chosen.sort(key=lambda name: -durations.get(name, 60))  # les plus longs d'abord : aucun ne finit seul à la fin
        with ProcessPoolExecutor(WORKERS) as pool:
            jobs = {pool.submit(run, name): name for name in chosen}
            failed, longest = 0, (0, "")
            for done, job in enumerate(as_completed(jobs), 1):
                good, seconds, report = job.result()
                durations[jobs[job]] = seconds
                failed, longest = failed + (not good), max(longest, (seconds, jobs[job]))
                if not good:
                    print(f"ÉCHEC {jobs[job]}\n{report}", flush=True)
                if sys.stdout.isatty():
                    print(f"\r{done}/{len(jobs)}", end="\r", flush=True)
    DURATIONS.parent.mkdir(exist_ok=True)
    DURATIONS.write_text(json.dumps(durations))
    print(f"{len(chosen)} tests, {failed} en échec, {time.monotonic() - started:.0f} s (le plus long : {longest[1].rpartition('.')[2]}, {longest[0]:.0f} s)")
    sys.exit(bool(failed) or not chosen)
