"""Tous les réglages de la pipeline, à un seul endroit. Chaque objet a sa copie de ceux de ses étapes : les lire avec state.setting."""

import json
import os
from pathlib import Path

CODE = Path(__file__).parent
ROOT = CODE.parent
DATA = Path(os.environ.get("MODEL_GENERATOR_DATA", ROOT / "donnees"))  # propre à cette machine ; les tests la mettent ailleurs, pour ne pas dépendre des réglages de l'utilisateur
PROJECTS_DIR = Path.home() / "Documents" / "Projets_3D"  # où naissent les nouveaux projets
PROJECTS_FILE = DATA / "projets.json"  # les projets connus de cette machine et la file, écrit par projects.py
ASSETS_DIR = ROOT / "assets"  # les objets d'avant les projets, seulement lus par migrate.py
PORT = 8765  # de l'interface, sur cette machine seulement
NOTIFICATIONS = False  # du navigateur, quand un objet attend, échoue ou se termine

# Combien d'objets peuvent se servir du même outil en même temps. Qui se sert de quoi : TOOLS, dans pipeline.py.
# Agent : 3 est prévu, après un essai réel (voir « Essais réels » dans notes/ameliorations.md).
PARALLEL = {"Gemini": 3, "Flow": 1, "GPU local": 1, "Colab": 1, "Blender": 3, "Agent": 1}

# --- Étape 1 : héros 2D (idées par Antigravity, images par Google Flow) ---
AGY = "agy"
CHROME = "google-chrome"
CHROME_PORT = 9222
CHROME_PROFILE = Path.home() / ".chrome-flow-profile"  # connecté au compte Google
PROMPT_MODE = "ideas"  # "ideas" : Gemini invente une idée par image ; "direct" : la description part telle quelle à Flow
IMAGE_MODELS = ["Nano Banana 3", "Nano Banana 2.1", "Nano Banana 2 Lite"]  # libellés de Flow, du meilleur au moins bon : si le quota est épuisé, le suivant sert de repli
IMAGE_MODEL = IMAGE_MODELS[0]
PROPOSALS = 4  # images par objet, par défaut
CUTOUT_MODEL = "birefnet-general-lite"  # la version complète dépasse les 8 Go de la carte graphique

# --- Étape 2 : brut 3D (TRELLIS.2 ou Pixal3D sur cette machine, TRELLIS.2 sur Colab) ---
TRELLIS_ON = "local"  # "local" : la carte de cette machine, forme seule ; "colab" : un GPU loué, avec la texture
RAW_MODELS = ["TRELLIS.2", "Pixal3D"]  # sur cette machine : le plus propre, ou le plus fidèle au dessin
RAW_MODEL = RAW_MODELS[0]
TRELLIS_CLI = Path.home() / ".local" / "share" / "trellis.cpp" / "v0.8.1" / "trellis-cli"  # l'installer : notes/fonctionnement.md
TRELLIS_WEIGHTS = TRELLIS_CLI.parent.parent / "poids"
PIXAL3D_WEIGHTS = TRELLIS_CLI.parent.parent / "poids_pixal3d"
PIXAL3D_ANGLE_RES = "512"  # celle du TRELLIS.2 rapide qui sert à trouver l'angle de vue du dessin
TRELLIS_SEED = 42  # celle du notebook
TRELLIS_GRID = 512  # finesse du brut local : le programme en sort jusqu'à 20 millions de faces, il en reste 2 à 4 millions
COLAB_CLI = ["uvx", "--from", "google-colab-cli==0.8.1", "colab"]
COLAB_NOTEBOOK = ROOT / "colab" / "colab_trellis2.ipynb"
COLAB_GPUS = ["L4", "A100"]  # par ordre de préférence
GPU_FILE = DATA / "gpu_loue"  # existe tant qu'un GPU est peut-être loué, même après une coupure ; écrit par services/colab.py
GPU_RETRY_S = 10  # pause entre deux tours de demandes de GPU (L4, A100, pause, L4...)
GPU_MAX_WAIT_S = 7200
DRIVE_REMOTE = "gdrive:"  # remote rclone
DRIVE_ROOT = "ModelGenerator_3D"  # doit être identique à DRIVE_ROOT dans le notebook
HF_TOKEN_FILE = Path.home() / ".cache" / "huggingface" / "token"
TRELLIS = {  # réglages envoyés au notebook dans job.json ; le calcul local ne lit que le premier
    "pipeline_type": "1024_cascade",
    "decimation_target": 1_000_000,
    "texture_size": 4096,
}

# --- Étape 3 : vues de détail (rendus argile par Blender, repeints par Google Flow) ---
BLENDER = "blender"
CLAY_SIZE = 2048  # côté des rendus argile, en pixels : la taille des images de Nano Banana 3
VIEW_MIN_IOU = 0.95  # silhouette repeinte / rendu argile : une bonne vue dépasse 0,97, une vue déformée tombe vers 0,86
AUTO_VIEWS = False  # accepter seul les six vues si toutes atteignent ce seuil ; un nouvel objet repart toujours sans

# --- Étape 4 : reconstruction (un agent écrit le script Blender) ---
AGENT = "codex"  # une clé de AGENTS
AGENT_MODEL = "gpt-6.3-astra"  # une clé de AGENT_MODELS[AGENT]
AGENT_EFFORT = "high"  # un des niveaux de ce modèle
# Leurs propres protections sont coupées : c'est services/sandbox.py qui les enferme. La consigne est ajoutée à la fin.
AGENTS = {
    "codex": ["codex", "exec", "--model", "{model}", "-c", "model_reasoning_effort={effort}", "--sandbox", "danger-full-access", "--subagents", "--skip-git-repo-check"],
    "claude": ["claude", "--model", "{model}", "--effort", "{effort}", "--dangerously-skip-permissions", "-p"],
    "agy": ["agy", "--model", "{model}", "--effort", "{effort}", "--dangerously-skip-permissions", "-p"],
}
# {agent: {modèle: (nom affiché, niveaux de réflexion)}}, avec les mots exacts de chaque CLI. Tous les modèles ont « high », le niveau de repli.
# shortcut: listes relevées le 2026-12-22, à refaire quand un modèle sort (`codex debug models`, `agy models`, `claude --help`).
_CODEX = ["low", "medium", "high", "xhigh", "max"]
_CLAUDE = ["low", "medium", "high", "xhigh", "max"]
_GEMINI = ["low", "medium", "high", "xhigh"]
AGENT_MODELS = {
    "codex": {
        "gpt-6.3-astra": ("GPT-6.3 Astra", [*_CODEX, "ultra", "persistent"]),
        "gpt-6.2-astra": ("GPT-6.2 Astra", [*_CODEX, "ultra"]),
        "gpt-6.2-sol": ("GPT-6.2 Sol", [*_CODEX, "ultra"]),
        "gpt-6.1-terra": ("GPT-6.1 Terra", [*_CODEX, "ultra"]),
        "gpt-6.1-sol": ("GPT-6.1 Sol", [*_CODEX, "ultra"]),
        "gpt-6-astra": ("GPT-6 Astra", [*_CODEX, "ultra"]),
        "gpt-6-sol": ("GPT-6 Sol", [*_CODEX, "ultra"]),
        "gpt-6-luna": ("GPT-6 Luna", _CODEX),
        "gpt-5.6-luna": ("GPT-5.6 Luna", _CODEX),
    },
    "claude": {
        "claude-opus-5-6": ("Opus 5.6", _CLAUDE),
        "claude-opus-5-5": ("Opus 5.5", _CLAUDE),
        "claude-sonnet-5-6": ("Sonnet 5.6", _CLAUDE),
        "claude-haiku-5-5": ("Haiku 5.5", _CLAUDE),
        "claude-fable-5-2": ("Fable 5.2", _CLAUDE),
    },
    "agy": {
        "gemini-4-neon": ("Gemini Neon", _GEMINI),
        "gemini-4-carbon": ("Gemini Carbon", ["low", "medium", "high"]),
        "gemini-helium": ("Gemini Helium", _GEMINI),
        "gemini-4-hydrogen": ("Gemini Hydrogen", _GEMINI),
    },
}
CODEX_LOGIN = Path.home() / ".codex" / "auth.json"
AGY_LOGIN = Path.home() / ".local" / "share" / "model_generator" / "agy"  # connexion dédiée, voir notes/decisions.md
AGY_LOGIN_FILES = ["antigravity-unified-session", "antigravity-cli/antigravity-oauth-token-unified"]  # sans le reste du dossier : agy y garderait l'historique des objets précédents
CLAUDE_LOGIN = Path.home() / ".claude" / ".credentials.json"

# --- Le flux d'images (Qwen traduit les prompts, le modèle choisi les dessine, sur cette machine) ---
FLUX_DIR = Path.home() / ".local" / "share" / "flux-images"  # l'installer : notes/fonctionnement.md
FLUX_TRANSLATOR = "Qwen3-4B-Q4_K_M.gguf"  # sur le processeur, 4,4 Go de mémoire vive ; un 0.8B comprend mal un thème en français
# files, options : pour sd-server. draw : les réglages d'une image. vram : mémoire libre à exiger avant de charger, en Mo. hint : montré dans la liste (temps mesurés le 2026-12-23).
_TAESDXL = {"--taesd": "taesdxl.safetensors"}  # un décodeur dix fois plus rapide que celui de SDXL
_TURBO = {"steps": 1, "sampler_name": "euler_a"}
FLUX_MODELS = {
    "SDXL Lightning": {"reference": "init_images", "files": {"-m": "sdxl_lightning_4step.safetensors"} | _TAESDXL, "options": ["--type", "q8_0"], "size": 1024, "draw": {"steps": 4, "sampler_name": "euler", "scheduler": "sgm_uniform"}, "vram": 5500, "hint": "5,4 s · le plus détaillé"},
    "SDXL-Turbo": {"reference": "init_images", "files": {"-m": "sd_xl_turbo_1.0_fp16.safetensors"} | _TAESDXL, "options": ["--type", "q8_0"], "size": 512, "draw": _TURBO, "vram": 5500, "hint": "0,6 s · le plus rapide"},
    "SD-Turbo": {"reference": "init_images", "files": {"-m": "sd_turbo.safetensors"}, "options": [], "size": 512, "draw": _TURBO, "vram": 5000, "hint": "0,8 s · brouillon"},
    "FLUX.2 klein 4B": {"reference": "extra_images", "files": {"--diffusion-model": "flux-2-klein-4b-Q4_K_M.gguf", "--llm": "Qwen3-4B-Q4_K_M.gguf", "--vae": "flux2_vae.safetensors"}, "options": ["--diffusion-fa"], "size": 512, "draw": {"steps": 4, "sampler_name": "euler"}, "vram": 6300, "hint": "5,3 s · le plus fidèle au prompt"},
}
FLUX_MAX_WAIT_S = 120  # chargement, ou une image
FLUX_KEEP = 500  # images gardées sur le disque, sans compter les favoris

# --- Écrit par settings.py : réglages de la machine et dernières valeurs utilisées, ils remplacent les valeurs ci-dessus ---
SETTINGS_FILE = DATA / "reglages.json"
if SETTINGS_FILE.is_file():
    globals().update(json.loads(SETTINGS_FILE.read_text()))
