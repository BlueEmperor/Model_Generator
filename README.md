# Model Generator

D'une idée en mots à un modèle 3D propre : un programme Python local, piloté depuis une page web.

| Étape | Ce qu'elle fait | Outils |
|---|---|---|
| 1. Héros 2D | invente des idées, les dessine, détoure l'image choisie | Antigravity (`agy`), Google Flow dans Chrome, carte graphique |
| 2. Brut 3D | transforme l'image en maillage | TRELLIS.2 ou Pixal3D sur cette machine, ou TRELLIS.2 sur Colab |
| 3. Vues de détail | rend six vues du brut et les fait repeindre | Blender, Google Flow |
| 4. Reconstruction | un agent réécrit l'objet proprement dans Blender | Codex, Claude ou Antigravity, dans un bac à sable |

## Ce qu'il faut

- **Linux x86-64.** Le programme tourne sur Ubuntu 26.04 ; il n'a pas été essayé ailleurs. Le bac à sable n'existe que sous Linux.
- **Une carte NVIDIA** avec son pilote (`nvidia-smi` doit répondre). Testé avec 8 Go de mémoire. Sans carte, le détourage se fait sur le processeur et le brut sur Colab.
- **Environ 15 Go de disque**, sans compter les projets.
- **Un compte Google** qui a accès à [Flow](https://flow.google.com/) et à Antigravity.
- **Un abonnement pour l'agent de l'étape 4** : Codex par défaut, sinon Claude ou Antigravity.

Flow, Colab et les agents consomment les quotas de ces comptes.

## Installation

### 1. Outils système

```bash
sudo apt install git curl bubblewrap
```

Google Chrome :

```bash
curl -fLo /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && sudo apt install /tmp/chrome.deb
```

[uv](https://docs.astral.sh/uv/), qui installe aussi Python 3.14 :

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Rouvre le terminal ensuite, pour que `~/.local/bin` soit dans le `PATH`.

### 2. Le programme

Le dépôt est privé : git demande un compte GitHub qui y a accès.

```bash
git clone -b refonte-interface https://github.com/BlueEmperor/Model_Generator.git
```

```bash
cd Model_Generator && uv sync
```

`uv sync` télécharge environ 3 Go, dont les bibliothèques CUDA.

### 3. Blender 5.3

Prends l'archive officielle, pas le paquet snap ou flatpak : le bac à sable a besoin du vrai dossier de Blender.

```bash
mkdir -p ~/.local/opt ~/.local/bin && curl -fL https://download.blender.org/release/Blender5.3/blender-5.3.0-linux-x64.tar.xz | tar -xJ -C ~/.local/opt
```

```bash
ln -s ~/.local/opt/blender-5.3.0-linux-x64/blender ~/.local/bin/blender
```

### 4. Antigravity, pour les idées

```bash
curl -fsSL https://antigravity.google/cli/install.sh | bash
```

```bash
agy login
```

Sans Antigravity, choisis **Prompt direct** dans la page : ta description part telle quelle à Flow.

### 5. L'agent de reconstruction

Un seul suffit. Il se choisit dans les réglages de la page.

**Codex** (par défaut) :

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
```

```bash
codex login
```

**Claude** :

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

```bash
claude auth login
```

**Antigravity** demande une seconde connexion, réservée au bac à sable, qui n'a pas accès au trousseau du système :

```bash
mkdir -p ~/.gemini ~/.local/share/model_generator/agy
```

```bash
bwrap --dev-bind / / --tmpfs /run/user --bind ~/.local/share/model_generator/agy ~/.gemini agy login --no-browser
```

### 6. TRELLIS.2, pour le brut 3D

Choisis l'un des deux, ou installe les deux : chaque objet peut avoir le sien.

#### Sur cette machine (par défaut)

Forme seule, sans texture. Compte 4 à 12 minutes par objet sur une RTX 2070 Max-Q, et jusqu'à 6,6 Go de mémoire de la carte.

Le programme, [trellis.cpp](https://github.com/pwilkin/trellis.cpp) 0.8.1 (700 Mo) :

```bash
mkdir -p ~/.local/share/trellis.cpp/v0.8.1 ~/.local/share/trellis.cpp/poids && curl -fL https://github.com/pwilkin/trellis.cpp/releases/download/v0.8.1/trellis-cuda-linux-x64.tar.gz | tar -xz -C ~/.local/share/trellis.cpp/v0.8.1
```

Les poids (5,2 Go). Prends bien ceux de `q8/` : ceux de `q4/` abîment les surfaces.

```bash
curl -fL --remote-name-all --output-dir ~/.local/share/trellis.cpp/poids "https://huggingface.co/ilintar/trellis2-gguf/resolve/main/q8/{dinov3,ss_flow,ss_dec,shape_flow_512,shape_flow_1024,shape_dec}.gguf"
```

Facultatif : Pixal3D (4,2 Go de plus), moins propre mais plus fidèle au dessin. Il se sert aussi des poids de TRELLIS.2.

```bash
mkdir -p ~/.local/share/trellis.cpp/poids_pixal3d && cd ~/.local/share/trellis.cpp/poids_pixal3d && for f in ss_flow shape_flow_512 shape_flow_1024; do curl -fL -o pixal3d_$f.gguf https://huggingface.co/raven38/pixal3d-sv-q8_0-v1/resolve/main/pixal3d_${f}_sv.gguf; done && curl -fLO https://huggingface.co/raven38/pixal3d-sv-q8_0-v1/resolve/main/pixal3d_naf.gguf && ln -s ../poids/{dinov3,ss_dec,shape_dec}.gguf .
```

#### Sur Colab

Avec texture, sur un GPU loué (L4 ou A100). Les fichiers passent par Google Drive.

1. Installe rclone :

   ```bash
   sudo apt install rclone
   ```

2. Crée un accès à Drive nommé exactement `gdrive`, avec le même compte Google que Colab. Utilise ton propre `client_id` ([marche à suivre](https://rclone.org/drive/#making-your-own-client-id)) : celui par défaut est partagé et souvent saturé.

   ```bash
   rclone config
   ```

3. Sur Hugging Face, accepte l'accès à [dinov3-vitl16-pretrain-lvd1689m](https://huggingface.co/facebook/dinov3-vitl16-pretrain-lvd1689m), crée un jeton de type *Read*, puis enregistre-le :

   ```bash
   uvx --from huggingface_hub hf auth login
   ```

4. Connecte l'outil Colab à Google :

   ```bash
   uvx --from google-colab-cli==0.8.1 colab sessions
   ```

5. Dans la page, règle **Calcul du brut** sur Colab. À chaque calcul, Google demande d'autoriser l'accès à Drive : la page affiche le lien.

## Lancer

```bash
uv run main.py
```

La page s'ouvre sur <http://127.0.0.1:8765/>. Ctrl+C dans le terminal arrête tout et rend le GPU loué.

Au premier passage :

- **Flow** ouvre une fenêtre Chrome à part (profil `~/.chrome-flow-profile`) et attend 5 minutes que tu te connectes à Google. La connexion est gardée ensuite.
- **Le détourage** télécharge son modèle.

Créer un objet et le suivre : [interface/README.md](interface/README.md).

## Vérifier l'installation

```bash
uv run tests/lancer.py
```

Environ 40 s. Ces tests se servent de Chrome et de Blender, mais jamais de Flow, de Colab ni des agents : ils ne consomment aucun quota, et ne vérifient donc pas les connexions.

## En cas de problème

| Message ou symptôme | Que faire |
|---|---|
| `TRELLIS.2 n'est pas installé` | Vérifie que `~/.local/share/trellis.cpp/` contient `v0.8.1/trellis-cli` et `poids/`. |
| `La carte graphique n'a pas assez de mémoire libre` | Ferme les programmes qui s'en servent, baisse la résolution ou choisis Colab. |
| `Token Hugging Face absent` | Refais le point 3 de Colab. |
| `Le CLI Colab n'est plus connecté à Google` | Refais le point 4 de Colab. |
| `Drive inaccessible` | Le compte Google autorisé dans la page doit être celui de rclone. |
| `Chrome ne répond pas sur le port 9222` | Ferme le programme qui occupe ce port. |

## Où sont les fichiers

- `~/Documents/Projets_3D/` : les nouveaux projets.
- `donnees/` : les réglages et la liste des projets de cette machine, hors de git.
- `src/config.py` : toutes les valeurs par défaut, dont les chemins ci-dessus.

Pour comprendre le code : [notes/PIPELINE_EXPLIQUE.md](notes/PIPELINE_EXPLIQUE.md), puis [notes/fonctionnement.md](notes/fonctionnement.md).
