"""Tous les réglages de la pipeline, à un seul endroit."""

from pathlib import Path

ROOT = Path(__file__).parent
ASSETS_DIR = ROOT / "assets"  # un dossier par objet : son contenu est l'état de la pipeline

# --- Étape 1 : héros 2D (idées par Antigravity, images par Google Flow) ---
AGY = "agy"
CHROME = "google-chrome"
CHROME_PORT = 9222
CHROME_PROFILE = Path.home() / ".chrome-flow-profile"  # connecté au compte Google
IMAGE_MODELS = ["Nano Banana 3", "Nano Banana 2.1", "Nano Banana 2 Lite"]  # libellés de Flow, du meilleur au moins bon : si le quota est épuisé, le suivant sert de repli
PROPOSALS = 4  # images par objet, par défaut
CUTOUT_MODEL = "birefnet-general-lite"  # la version complète dépasse les 8 Go de la carte graphique

# --- Étape 2 : brut 3D (TRELLIS.2 sur Colab) ---
COLAB_CLI = ["uvx", "--from", "google-colab-cli==0.8.1", "colab"]
COLAB_NOTEBOOK = ROOT / "colab" / "colab_trellis2.ipynb"
COLAB_GPUS = ["L4", "A100"]  # par ordre de préférence
GPU_RETRY_S = 300  # attente entre deux tours de demandes de GPU
GPU_MAX_WAIT_S = 7200
DRIVE_REMOTE = "gdrive:"  # remote rclone
DRIVE_ROOT = "ModelGenerator_3D"  # doit être identique à DRIVE_ROOT dans le notebook
HF_TOKEN_FILE = Path.home() / ".cache" / "huggingface" / "token"
TRELLIS = {  # réglages envoyés au notebook dans job.json
    "pipeline_type": "1024_cascade",
    "decimation_target": 1_000_000,
    "texture_size": 4096,
}

# --- Étape 3 : vues de détail (rendus argile par Blender, repeints par Google Flow) ---
BLENDER = "blender"
CLAY_SIZE = 2048  # côté des rendus argile, en pixels : la taille des images de Nano Banana 3
VIEW_MIN_IOU = 0.95  # silhouette repeinte / rendu argile : une bonne vue dépasse 0,97, une vue déformée tombe vers 0,86
