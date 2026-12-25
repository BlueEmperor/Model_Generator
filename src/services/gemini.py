"""Gemini, par le CLI d'Antigravity : une question, une réponse dans la forme demandée."""

import json
import subprocess

import config


def ask(prompt: str, schema: dict, timeout: int) -> dict:
    try:
        result = subprocess.run(
            [config.AGY, "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema), "--print-timeout", f"{timeout}s"],
            cwd=config.CODE, stdin=subprocess.DEVNULL,  # sinon agy peut attendre une saisie sans fin
            capture_output=True, text=True, timeout=timeout + 60,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Gemini n'a pas répondu en {timeout + 60} s.") from None
    if result.returncode != 0:
        raise RuntimeError(f"agy a échoué : {(result.stderr or result.stdout).strip()[-500:]}")
    answer = json.loads(result.stdout)
    if answer.get("status") != "SUCCESS" or not answer.get("structured_output"):
        raise RuntimeError(f"Gemini n'a pas répondu comme demandé : {answer.get('error') or answer.get('status')}")
    return answer["structured_output"]
