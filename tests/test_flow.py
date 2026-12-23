"""Le retour des images de Flow, sur une fausse page dans un vrai Chrome : uv run tests/lancer.py flow"""

import os
import signal
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import config
from services import flow

# Ce que `_collect` lit de Flow. Une session de `asking` n'a plus de quota : elle attend le choix d'un autre modèle.
# `refused` : Flow a d'abord essayé, et laisse une tuile en échec. `late` : les sessions ne sont listées qu'après ce délai, en ms.
# `slow` : délai avant la première image, en ms ; les autres suivent une à une. Un texte laissé dans l'éditeur (`draft`) revient après un
# changement de session, à la place du prompt demandé.
# `writing` : pendant ce délai, l'agent écrit encore ; la question est là, mais un clic se perd.
PAGE = """
<flow-base-prompt-box><div class="ProseMirror" contenteditable></div></flow-base-prompt-box>
<flow-agent-panel></flow-agent-panel><main></main><div class="cdk-overlay-container"></div>
<script>
const panel = document.querySelector('flow-agent-panel'), editor = document.querySelector('.ProseMirror')
const overlay = document.querySelector('.cdk-overlay-container')
let made = 0, opened = 0, draft = ''
function draw({ prompt }, model) {
  const tile = document.createElement('flow-grid-tile-container')
  tile.innerHTML = `<flow-image-tile><img class="image" data-media-id="m${++made}" src="x${made}"><button><mat-icon>redo</mat-icon></button>
    <flow-tile-hover-footer><button>Titre</button></flow-tile-hover-footer></flow-image-tile>`
  const [redo, title] = tile.querySelectorAll('button')
  redo.onclick = () => { editor.innerText = draft || prompt; draft = '' }
  title.onmouseenter = () => (overlay.innerHTML = `<div class="metadata"><div class="metadata-row">Date : 23 déc.</div><div class="metadata-row">🍌 ${model}</div></div>`)
  title.onmouseleave = () => (overlay.innerHTML = '')
  document.querySelector('main').prepend(tile)
}
function list() {
  panel.innerHTML = '<button class="create-session-button">+</button>'
  for (const session of sessions) {
    const button = document.createElement('button')
    button.className = 'session-item-button'
    button.onclick = () => open(session)
    panel.append(button)
  }
}
function open(session) {
  opened++
  draft = editor.innerText.trim()
  panel.innerHTML = '<button><mat-icon>forum</mat-icon></button><p></p>'
  panel.querySelector('button').onclick = list
  panel.querySelector('p').innerText = session.message
  if (!session.asking) return
  const option = document.createElement('button')
  option.className = 'option-button'
  option.innerText = refused ? 'Use 🍌 Nano Banana 2.1 instead' : 'Switch to Nano Banana 2.1'
  option.onclick = () => { if (busy()) return (option.disabled = true); session.asking = false; option.remove(); setTimeout(draw, 200, session, 'Nano Banana 2.1') }
  panel.append(option, busy() ? ' stop' : ' arrow_forward')
}
function begin([all, refused, late, writing, slow]) {
  const start = performance.now()
  Object.assign(window, { sessions: late ? [] : all, refused, busy: () => performance.now() < start + writing })
  list()
  if (late) setTimeout(() => { sessions = all; list() }, late)
  if (refused) for (const session of all) if (session.asking) document.querySelector('main').append(document.createElement('flow-grid-tile-container'))
  all.forEach((session, n) => session.asking || setTimeout(draw, slow + 700 * n, session, 'Nano Banana 3'))
}
</script>"""


# Un objet arrêté pendant que Flow dessine.
STOPPED = """
import signal, sys
signal.signal(signal.SIGINT, signal.default_int_handler)
sys.path.insert(0, {root!r})
from services import flow
flow.CDP, flow.URL = "http://127.0.0.1:{port}", "data:text/html,flow"
with flow.open_page() as page:
    print("ouvert", flush=True)
    {then}
"""
WAITING = "page.wait_for_timeout(60_000)"
# L'arrêt tombe pendant que Playwright lit une réponse de Chrome, ce qui casse sa connexion si une exception en sort.
READING = """
    import asyncio, os, signal
    real = asyncio.StreamReader._wait_for_data
    async def cut(*_):
        asyncio.StreamReader._wait_for_data = real
        os.kill(os.getpid(), signal.SIGINT)
    asyncio.StreamReader._wait_for_data = cut
    for _ in range(100): page.evaluate("1")
"""


class Flow(unittest.TestCase):
    def test_arret(self):
        """Arrêter ferme l'onglet de cet objet, vite, et laisse Chrome ouvert pour les autres."""
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome", args=[f"--remote-debugging-port={port}"])
            browser.new_page()

            def tabs():
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list") as answer:
                    return answer.read().decode().count("data:text/html,flow")
            for then in (WAITING, READING):
                with self.subTest(then):
                    process = subprocess.Popen([sys.executable, "-c", STOPPED.format(root=str(config.CODE), port=port, then=then)], stdout=subprocess.PIPE, start_new_session=True, text=True)
                    self.addCleanup(process.stdout.close)
                    self.assertEqual(process.stdout.readline(), "ouvert\n")
                    if then == WAITING:
                        self.assertGreater(tabs(), 0)
                        os.killpg(process.pid, signal.SIGINT)
                    self.assertNotEqual(process.wait(10), 0)
                    deadline = time.monotonic() + 5
                    while tabs() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertEqual(tabs(), 0)
            browser.close()

    def collect(self, prompts, asking, refused=False, late=0, writing=0, slow=100):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_default_timeout(1000)
            page.set_content(PAGE)
            page.evaluate("begin", [[
                {"prompt": prompt, "message": flow.message(prompt, False, n + 1, len(prompts)), "asking": n in asking} for n, prompt in enumerate(prompts)
            ], refused, late, writing, slow])
            with patch.object(flow, "_download", lambda _page, src: src), patch.object(flow, "IMAGES_MAX_WAIT_S", 15), patch("builtins.print"):
                images = list(flow._collect(page, prompts, ["Nano Banana 2.1"]))
                self.opened = page.evaluate("opened")
            browser.close()
            return images

    def test_prompts_identiques(self):
        """Quatre fois le même texte, deux sessions sans quota : chacune reçoit sa réponse, et chaque image garde son vrai modèle."""
        images = self.collect(["un coffre\nfond blanc"] * 4, asking={0, 2})
        self.assertEqual([n for n, _, _ in images], [0, 1, 2, 3])
        self.assertEqual(sorted(model for _, _, model in images), ["Nano Banana 2.1"] * 2 + ["Nano Banana 3"] * 2)
        self.assertEqual(len({src for _, src, _ in images}), 4)

    def test_prompts_differents(self):
        """Chaque image rejoint son texte, même mêlé à des textes identiques."""
        images = self.collect(["un canon", "un coffre", "un coffre"], asking={0})
        self.assertEqual({n: model for n, _, model in images}, {0: "Nano Banana 2.1", 1: "Nano Banana 3", 2: "Nano Banana 3"})

    def test_quota_epuise_en_route(self):
        """Vu en réel le 2026-12-23 : une génération refusée laisse une tuile, le bouton finit par « instead », et la liste des sessions tarde."""
        images = self.collect(["un cactus"] * 4, asking={1, 3}, refused=True)
        self.assertEqual(sorted(model for _, _, model in images), ["Nano Banana 2.1"] * 2 + ["Nano Banana 3"] * 2)
        images = self.collect(["un phare"] * 2, asking={0, 1}, late=1500)
        self.assertEqual([model for _, _, model in images], ["Nano Banana 2.1"] * 2)

    def test_question_pendant_que_l_agent_ecrit(self):
        """Vu en réel le 2026-12-23 : une réponse donnée avant la fin de son message ne part jamais."""
        images = self.collect(["un phare"] * 2, asking={0, 1}, writing=3000)
        self.assertEqual([model for _, _, model in images], ["Nano Banana 2.1"] * 2)

    def test_prompt_de_l_image_d_avant(self):
        """Vu en réel le 2026-12-23 : les sessions changent entre deux images, et une sur deux était lue avec le prompt de la précédente."""
        images = self.collect(["un canon", "un coffre", "un phare", "un cactus"], asking=set())
        self.assertEqual({(n, src) for n, src, _ in images}, {(n, f"x{n + 1}") for n in range(4)})

    def test_sessions_ouvertes_une_fois(self):
        """Rien à répondre : les sessions sont lues une fois, puis le client attend les images sans en changer."""
        images = self.collect(["un phare"] * 4, asking=set(), slow=8000)
        self.assertEqual(len(images), 4)
        self.assertEqual(self.opened, 4)
