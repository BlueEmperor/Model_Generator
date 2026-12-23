"""Le retour des images de Flow, sur une fausse page dans un vrai Chrome : uv run python -m unittest tests.test_flow"""

import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from services import flow

# Ce que `_collect` lit de Flow. Une session de `asking` n'a plus de quota : elle attend le choix d'un autre modèle.
PAGE = """
<flow-base-prompt-box><div class="ProseMirror" contenteditable></div></flow-base-prompt-box>
<flow-agent-panel></flow-agent-panel><main></main><div class="cdk-overlay-container"></div>
<script>
const panel = document.querySelector('flow-agent-panel'), editor = document.querySelector('.ProseMirror')
const overlay = document.querySelector('.cdk-overlay-container')
let made = 0
function draw({ prompt }, model) {
  const tile = document.createElement('flow-grid-tile-container')
  tile.innerHTML = `<flow-image-tile><img class="image" data-media-id="m${++made}" src="x${made}"><button><mat-icon>redo</mat-icon></button>
    <flow-tile-hover-footer><button>Titre</button></flow-tile-hover-footer></flow-image-tile>`
  const [redo, title] = tile.querySelectorAll('button')
  redo.onclick = () => (editor.innerText = prompt)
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
  panel.innerHTML = '<button><mat-icon>forum</mat-icon></button><p></p>'
  panel.querySelector('button').onclick = list
  panel.querySelector('p').innerText = session.message
  if (!session.asking) return
  const option = document.createElement('button')
  option.className = 'option-button'
  option.innerText = 'Switch to Nano Banana 2.1'
  option.onclick = () => { session.asking = false; option.remove(); setTimeout(draw, 200, session, 'Nano Banana 2.1') }
  panel.append(option)
}
function begin(all) {
  window.sessions = all
  list()
  for (const session of all) if (!session.asking) setTimeout(draw, 100, session, 'Nano Banana 3')
}
</script>"""


class Flow(unittest.TestCase):
    def collect(self, prompts, asking):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.set_content(PAGE)
            page.evaluate("all => begin(all)", [
                {"prompt": prompt, "message": flow.message(prompt, False, n + 1, len(prompts)), "asking": n in asking} for n, prompt in enumerate(prompts)
            ])
            with patch.object(flow, "_download", lambda _page, src: src), patch("builtins.print"):
                images = list(flow._collect(page, prompts, ["Nano Banana 2.1"], imported=0))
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


if __name__ == "__main__":
    unittest.main()
