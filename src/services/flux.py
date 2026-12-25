"""Le flux d'images, sur cette machine : Qwen traduit le prompt (processeur), le modèle choisi le dessine (carte graphique). L'installer : notes/fonctionnement.md.

Rien ne se charge sans un ordre de l'utilisateur. Le modèle est déchargé sur demande, après inactivité ou quand la pipeline a besoin de la carte.
"""

import base64
import io
import json
import random
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from functools import lru_cache
from http.client import HTTPException
from pathlib import Path
from uuid import uuid4

from state import load_json, save_json

from PIL import Image, ImageOps

import config
from services import flux_library, gemini
from services.flux_library import favorite, favorites, find, gallery

STYLES = {  # ceux de la page
    "3D stylisée": "stylized 3D render, clean game asset",
    "Argile": "matte clay sculpture, handmade, soft studio light",
    "Croquis": "pencil sketch, hand-drawn lines on paper",
    "Réaliste": "photorealistic, highly detailed, natural materials",
}
FRAMING = "single subject, whole subject visible, centered, three-quarter view, plain light grey background"
# Les règles travaillent sur le texte traduit. Les détails viennent avant les changements de silhouette.
ACCENTS = {
    "animal|cat|dog|bird|fox|rabbit|dragon|bear|kitten": ["expressive eyes", "delicate markings", "a curious posture"],
    "tree|flower|plant|leaf|garden|cactus": ["fine leaf veins", "tiny dew drops", "a few new buds"],
    "robot|vehicle|car|ship|train|machine": ["fine panel seams", "small indicator lights", "inset vents"],
    "house|tower|castle|building|lighthouse": ["fine architectural trim", "subtle weathering", "warm light inside"],
}
DRIFT = [
    ("", ["intricate surface texture", "subtle reflections", "fine decorative lines"]),
    ("red|blue|green|black|white|yellow|pink|gold|orange|purple|grey|gray|brown|color|monochrome",
     ["teal and cream accents", "navy and gold accents", "mint and coral accents", "burgundy accents"]),
    ("wood|wooden|steel|metal|metallic|glass|clay|ceramic|stone|fabric|plastic|marble|leather",
     ["brushed copper details", "glazed ceramic details", "stitched fabric details", "carved wood details"]),
    ("round|thin|tall|wide|flat|angular|slender|compact|curved",
     ["gently curved contours", "angular contours", "compact proportions", "an asymmetric silhouette"]),
]


def drift(text, diversity, seed, reference):
    rng = random.Random(seed)

    def mentions(words):
        return re.search(r"\b(" + words + r")\b", text, re.I)

    details = []
    for index, (words, options) in enumerate(DRIFT):
        if diversity <= index * 25 or (words and mentions(words)):
            continue
        if not index:
            options = next((values for pattern, values in ACCENTS.items() if mentions(pattern)), options)
        if reference and index == 3:
            continue
        details.append(rng.choice(options))
    return details


TRANSLATOR = "Translate this image description to English. Keep every detail, add nothing. If it is already in English, repeat it. Answer only with the translation."
IMPROVER = """You improve prompts for an image generator that draws one single object or character on a plain background.
Rewrite the prompt below in French, clearer, longer and more precise: 40 to 70 words, short phrases separated by commas, the subject first.
Keep the user's idea and every detail they gave. Add concrete visible details that fit it: overall shape and proportions, main parts, materials, colors, surface details.
Never mention the art style, the camera, the lighting, the background, a brand, a game or a film. Never use a negation: say what is there.
Answer only with the new prompt. Do not use any tool and do not generate images.

Prompt: """
BUSY = "La pipeline a besoin de la carte graphique. Recharge le modèle quand elle aura fini."

_spawner = ThreadPoolExecutor(1)  # setpriv tue le programme avec le fil qui l'a lancé : celui-ci vit autant que le serveur
_changing = threading.RLock()  # démarrer ou arrêter les programmes
_drawing = threading.Lock()  # une image à la fois
_running: dict[str, tuple[subprocess.Popen, int]] = {}  # {"image" ou "texte": (programme, port)} ; vide : rien de chargé
_model = ""  # le dernier modèle demandé
_ready = False  # les deux programmes répondent
_error = ""  # pourquoi le dernier chargement a échoué
_last = 0
_pending = None
_series = None
_settings = None  # paramètres figés, référence comprise, tant que la série peut reprendre
_instance = ""  # distingue deux chargements, même du même modèle
_idle_since = 0.
_reason = ""
_stats = {"images": 0, "seconds": 0., "bytes": 0}
IDLE_MINUTES = (5, 1, 10, 30, 0)


@lru_cache(maxsize=1)
def _minutes(path):
    try:
        delay = load_json(path).get("minutes")
        if type(delay) is int and delay in IDLE_MINUTES:
            return delay
    except (OSError, ValueError, AttributeError):
        pass
    return IDLE_MINUTES[0]


def idle_minutes():
    return _minutes(flux_library.folder() / "veille.json")


def configure(minutes):
    if type(minutes) is not int or minutes not in IDLE_MINUTES:
        raise ValueError("Délai de déchargement invalide.")
    with _changing:
        root = flux_library.folder()
        root.mkdir(parents=True, exist_ok=True)
        save_json({"minutes": minutes}, root / "veille.json")
        _minutes.cache_clear()


def _check_idle(programs):
    """Le surveillant reste actif même sans navigateur. Ne touche jamais au chargement suivant."""
    with _changing:
        if _running != programs or not _ready:
            return False
        if any(process.poll() is not None for process, _ in programs.values()):
            stop("Un moteur local s’est arrêté. Recharge le modèle.")
            return False
        minutes = idle_minutes()
        if minutes and _pending is None and time.monotonic() - _idle_since >= minutes * 60:
            stop("Déchargé après inactivité")
            return False
        return True


@lru_cache(maxsize=4)
def _features(path, modified):
    """Les routes sont compilées dans sd-server. Un autre binaire peut ne pas les proposer."""
    binary = path.read_bytes()
    if b"/sdapi/v1/img2img" not in binary or b"init_images" not in binary:
        return set()
    return {"init_images", "extra_images"} if b"extra_images" in binary else {"init_images"}


def reference_mode(model):
    path = config.FLUX_DIR / "sd.cpp" / "sd-server"
    try:
        available = _features(path, path.stat().st_mtime_ns)
    except OSError:
        return None
    if model.get("reference") in available:
        return model["reference"]
    if model.get("reference") == "extra_images" and "init_images" in available:
        return "init_images"
    return None


def status() -> dict:
    """Pour la page. `state` : off, loading ou ready."""
    with _changing:
        return _status()


def _status():
    programs = list(_running.values())
    alive = bool(programs) and all(process.poll() is None for process, _ in programs)
    return {
        "models": [{"name": name, "vram": model["vram"], "hint": model["hint"], "size": model["size"], "reference": reference_mode(model)} for name, model in config.FLUX_MODELS.items()],
        "series": _series.copy() if _series else None,
        "session": _stats.copy(), "minutes": idle_minutes(), "delays": sorted(IDLE_MINUTES),
        "instance": _instance, "busy": _pending is not None, "reason": _reason,
        "qwenDrift": True, "keep": config.FLUX_KEEP, "model": _model, "state": "off" if not alive else "ready" if _ready else "loading", "error": _error,
    }


def load(name: str) -> None:
    """Commence à charger ce modèle, à la place de l'autre ; `status` dit quand il est prêt. Sous le verrou de la file : la pipeline ne doit pas prendre la carte en même temps."""
    global _model, _error, _instance
    model, weights = config.FLUX_MODELS[name], config.FLUX_DIR / "modeles"
    commands = {
        "image": [config.FLUX_DIR / "sd.cpp" / "sd-server", *(part for option, file in model["files"].items() for part in (option, weights / file)), *model["options"], "--eager-load", "--listen-port"],
        "texte": [config.FLUX_DIR / "llama.cpp" / "llama-b13665" / "llama-server", "-m", weights / config.FLUX_TRANSLATOR, "-t", "4", "-c", "2048", "-np", "1", "-ngl", "0", "--port"],
    }
    if missing := [str(part) for command in commands.values() for part in command if isinstance(part, Path) and not part.is_file()]:
        raise RuntimeError(f"« {name} » n'est pas installé, il manque {', '.join(missing)} : voir notes/fonctionnement.md.")
    stop()
    if (free := _free_memory()) < model["vram"]:
        raise RuntimeError(f"La carte graphique n'a que {free / 1000:.1f} Go libres, « {name} » en demande {model['vram'] / 1000:.1f}. Ferme ce qui s'en sert, puis recommence.")
    with _changing:
        _model, _error, _instance = name, "", uuid4().hex
        try:
            for program, command in commands.items():
                port = _free_port()
                command = ["setpriv", "--pdeathsig", "KILL", *(str(part) for part in command), str(port)]
                _running[program] = _spawner.submit(subprocess.Popen, command, cwd=config.FLUX_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).result(), port
        except OSError:
            stop()  # même si le second programme est le seul à avoir échoué
            raise
        threading.Thread(target=_watch, args=[dict(_running)], daemon=True).start()


def stop(reason="", instance=None, series=None) -> None:
    """Rend la carte. Une image en cours est perdue."""
    global _ready, _last, _pending, _instance, _reason, _error, _series, _settings
    with _changing:
        if instance is not None and instance != _instance:
            raise ValueError("Le modèle a changé. Vérifie le chargement actuel.")
        if series is not None and (not _series or _series["id"] != series):
            raise ValueError("La série a changé.")
        _series = _settings = None
        if _running or not reason:
            _reason = reason
        _pending, _instance = None, ""
        _error = ""
        _last += 1  # invalide aussi les demandes qui attendent le verrou de dessin
        for process, _ in _running.values():
            process.kill()  # rien à enregistrer
        for process, _ in _running.values():
            process.wait()  # la carte n'est rendue qu'à ce moment-là
        _running.clear()
        _ready = False


def _watch(programs: dict) -> None:
    """Attend que ces programmes répondent, tant qu'ils n'ont pas été remplacés."""
    global _ready, _error, _idle_since
    deadline = time.monotonic() + config.FLUX_MAX_WAIT_S
    waited = {"image": "", "texte": "health"}
    while waited and _running == programs and time.monotonic() < deadline and all(process.poll() is None for process, _ in programs.values()):
        for name, path in list(waited.items()):
            with suppress(OSError):  # pas encore prêt
                urllib.request.urlopen(f"http://127.0.0.1:{programs[name][1]}/{path}", timeout=5).close()
                del waited[name]
        time.sleep(0.3)
    with _changing:
        if _running != programs:
            return
        _ready = not waited
        if waited:
            stop()
            _error = f"« {_model} » n'a pas pu se charger. Vérifie la mémoire disponible."
            return
        _idle_since = time.monotonic()
    while _check_idle(programs):
        time.sleep(1)


def reserve(instance=None) -> int:
    """Réserve dès la réception, avant de relâcher le verrou de la file."""
    global _last, _pending
    with _changing:
        if status()["state"] != "ready":
            raise ValueError("Aucun modèle n'est chargé. Clique sur « Charger ».")
        if instance is not None and instance != _instance:
            raise ValueError("Le modèle a changé. Relance la série.")
        if _pending is not None:
            raise ValueError("Une image est déjà en cours.")
        _last += 1
        _pending = _last
        return _last


def start_series(instance, limit, settings):
    """Un seul travailleur conserve la réservation entre deux images, même sans page ouverte."""
    global _series, _settings
    if type(limit) is not int or limit not in (0, 1, 4, 10, 50):
        raise ValueError("Choisis 1, 4, 10, 50 images ou le mode infini.")
    with _changing:
        number = reserve(instance)
        _settings = settings
        _series = {"id": uuid4().hex, "limit": 1 if settings["seed"] is not None else limit,
                   "count": 0, "state": "running", "error": ""}
        _launch(number)


def control_series(key, pause):
    with _changing:
        if not _series or key != _series["id"]:
            raise ValueError("La série a changé.")
        if pause:
            if _series["state"] == "running":
                _series["state"] = "pausing"
        elif _series["state"] in ("paused", "error"):
            number = reserve()
            _series.update(state="running", error="")
            _launch(number)
        else:
            raise ValueError("Cette série ne peut pas reprendre.")


def _launch(number):
    global _pending
    try:
        threading.Thread(target=_generate, args=(number, _series, _settings), daemon=True).start()
    except RuntimeError as error:
        _series.update(state="error", error=str(error))
        _pending = None
        raise


def _generate(number, series, settings):
    global _pending, _idle_since, _settings
    while True:
        try:
            _draw(number, **settings)
        except Exception as error:  # rendre la réservation même en cas de réponse moteur inattendue
            with _changing:
                if _pending == number:
                    series.update(state="error", error=str(error) or "Échec du moteur local.")
                    _pending = None
                    _idle_since = time.monotonic()
            return
        with _changing:
            if _pending != number:  # remplacement, arrêt manuel ou priorité à la pipeline
                return
            series["count"] += 1
            if series["count"] == series["limit"]:
                series["state"] = "done"
                _settings = None
            elif series["state"] == "pausing":
                series["state"] = "paused"
            else:
                continue
            _pending = None
            _idle_since = time.monotonic()
            return


def _creative_detail(text, style, diversity, seed, reference):
    """Même Qwen sur CPU que la traduction, sans remplacer la description originale."""
    scope = ["one subtle surface detail", "a detail and a color accent",
             "a detail, color accent and material", "a bold reinterpretation of details, colors and materials"]
    instruction = (
        "Suggest " + scope[(diversity - 1) // 25] + " suited to the described subject and style. "
        "Keep all stated features. No new subject, scene or camera. "
        "Return only the added visual details in English, as a short phrase of at most 20 words in the JSON field detail."
    )
    if reference:
        instruction += " Match the reference subject's identity, silhouette, proportions and colors."
    schema = {"type": "object", "properties": {"detail": {"type": "string"}}, "required": ["detail"]}
    messages = [{"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps({"subject": text, "style": style}, ensure_ascii=False)}]
    answer = _ask("texte", "v1/chat/completions", {
        "messages": messages, "max_tokens": 80, "seed": seed, "temperature": 0.25 + diversity / 160,
        "response_format": {"type": "json_object", "schema": schema},
        "chat_template_kwargs": {"enable_thinking": False},
    })
    choice = answer["choices"][0]
    detail = json.loads(choice["message"]["content"])["detail"]
    if choice.get("finish_reason") == "length" or not isinstance(detail, str) or not 1 <= len(detail.strip()) <= 200:
        raise ValueError("Détail incomplet.")
    return " ".join(detail.split())


def draw(number, prompt, style, diversity, reference, seed, description, replay, qwen=False, parent=None):
    """Rend le nom et les réglages réellement utilisés, traduction comprise."""
    global _pending, _idle_since
    try:
        return _draw(number, prompt, style, diversity, reference, seed, description, replay, qwen, parent)
    finally:
        with _changing:
            if _pending == number:
                _pending = None
                _idle_since = time.monotonic()


def _draw(number, prompt, style, diversity, reference, seed, description, replay, qwen, parent):
    with _drawing:
        if number != _last:
            raise RuntimeError("Une demande plus récente a pris la place de celle-ci.")
        started = time.monotonic()
        model_name = _model
        model = config.FLUX_MODELS[model_name]
        mode = reference_mode(model) if reference else None
        if reference and not mode:
            raise ValueError("Ce moteur ne prend pas en charge les variations avec référence.")
        locked = seed is not None
        seed = seed if locked else random.randrange(2**31)
        meta = {"prompt": prompt, "model": model_name, "style": style, "diversity": diversity}
        if parent:
            meta["parent"] = parent
        if replay:
            if any(replay[k] != v for k, v in meta.items()) or seed != replay["parameters"]["seed"]:
                raise ValueError("Ces réglages ne correspondent plus à la fiche.")
            meta.update(qwen=replay.get("qwen", False), drift=replay.get("drift"))
            wanted = replay["parameters"].copy()
            description = replay.get("description", description)
            if reference:
                if replay.get("mode") == "extra_images" and mode != "extra_images":
                    raise ValueError("La référence native de cette fiche est indisponible.")
                mode = replay.get("mode", "init_images")
        else:
            text = _translate(prompt)
            style_text = description if style in STYLES else _translate(description)
            meta.update(qwen=qwen, drift="rules" if diversity else "off")
            details = drift(text + " " + style_text, diversity, seed, reference)
            if qwen and diversity:
                try:
                    details = [_creative_detail(text, style_text, diversity, seed, reference)]
                    meta["drift"] = "qwen"
                except (RuntimeError, ValueError, TypeError, KeyError, IndexError, AttributeError):
                    meta["drift"] = "fallback"
            if reference:
                details.insert(0, "preserve the subject's identity, silhouette and proportions")
            wanted = {"prompt": ", ".join([text, *details, style_text, FRAMING]), "seed": seed,
                      "cfg_scale": 1, "width": model["size"], "height": model["size"]} | model["draw"]
            if reference:
                # Quatre pas au minimum pour garder au moins un pas après débruitage, même en Turbo.
                wanted.update(steps=max(4, wanted["steps"]), denoising_strength=round(0.28 + 0.6 * diversity / 100, 3))
        meta.update(parameters=wanted.copy(), locked=locked, description=description, mode=mode)
        if reference:
            wanted["init_images"] = [_square(reference, wanted["width"])]
            if mode == "extra_images":
                wanted["extra_images"] = wanted["init_images"]
        if number != _last:
            raise RuntimeError("Cette demande a été remplacée.")
        answer = _ask("image", "sdapi/v1/img2img" if reference else "sdapi/v1/txt2img", wanted)
        if number != _last:
            raise RuntimeError("Cette demande a été remplacée.")
        meta["seconds"] = round(time.monotonic() - started, 3)
        if not answer.get("images"):
            raise RuntimeError("Le modèle n’a renvoyé aucune image.")
        with _changing:
            if number != _last:
                raise RuntimeError("Génération arrêtée.")
            result = flux_library.save(base64.b64decode(answer["images"][0]), meta, reference)
            _stats["images"] += 1
            _stats["seconds"] += meta["seconds"]
            _stats["bytes"] += result["bytes"]
            return result


def improve(prompt: str) -> str:
    """Le même prompt, plus long et plus précis, écrit par Gemini."""
    schema = {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"]}
    return " ".join(gemini.ask(IMPROVER + prompt, schema, 60)["prompt"].split())


@lru_cache(maxsize=50)
def _translate(prompt: str) -> str:
    """Ces modèles ne lisent bien que l'anglais. Une seule fois par prompt : un long prend une dizaine de secondes."""
    messages = [{"role": "system", "content": TRANSLATOR}, {"role": "user", "content": prompt}]
    answer = _ask("texte", "v1/chat/completions", {"messages": messages, "max_tokens": 400, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}})
    return " ".join(answer["choices"][0]["message"]["content"].split()).strip(' ."')


def _ask(name: str, path: str, content: dict) -> dict:
    """Interroge un des deux programmes, déjà chargé."""
    program = _running.get(name)
    if program:
        request = urllib.request.Request(f"http://127.0.0.1:{program[1]}/{path}", json.dumps(content).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=config.FLUX_MAX_WAIT_S) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"« {_model} » a refusé la demande (code {error.code}).") from None
        except (OSError, HTTPException):  # la connexion est coupée : par `stop`, ou le programme est tombé
            pass
    raise RuntimeError(f"« {_model} » n'est plus chargé.")


def _square(reference: bytes, size: int) -> str:
    with Image.open(io.BytesIO(reference)) as image:
        content = io.BytesIO()
        ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (size, size)).save(content, "PNG")
    return base64.b64encode(content.getvalue()).decode()


def _free_memory() -> int:
    """En Mo."""
    try:
        return int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], timeout=5, text=True).split()[0])
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        raise RuntimeError("Mémoire graphique inaccessible. Vérifie le pilote NVIDIA et nvidia-smi.") from None


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
