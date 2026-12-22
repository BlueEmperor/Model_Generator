"""L'interface de démonstration dans un vrai Chrome : uv run python -m unittest tests.test_interface"""

import unittest

from playwright.sync_api import sync_playwright

import config

PAGE = config.ROOT / "maquette"


class Interface(unittest.TestCase):
    def setUp(self):
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch(channel="chrome")
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1440, "height": 900})
        self.page.set_default_timeout(10_000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda message: message.type == "error" and self.errors.append(message.text))

    def open(self, screen):
        self.page.goto("about:blank")
        self.page.goto(f"{(PAGE / 'index.html').as_uri()}#{screen}")

    def test_boutons(self):
        """Chaque bouton de chaque écran et de chaque fenêtre mène à une action et à une icône qui existent."""
        broken = """[
            ...[...document.querySelectorAll('[data-a]')].map(b => b.dataset.a).filter(a => !(a.match(/^\\w+/)[0] in ACTIONS)),
            ...[...document.querySelectorAll('svg')].filter(svg => svg.textContent === 'undefined').map(svg => svg.parentElement.outerHTML),
        ]"""
        windows = ["settings", "new", "files", "history", "critique", "gallery", "series", "faces", "stop", "dirs", "restart", "viewer", "rerun-0", "inspect-0", "image-r1"]
        for screen in ("pipeline", "graphe", "atelier"):
            self.open(screen)
            for moment in self.page.evaluate("Object.keys(MOMENTS)"):
                self.page.evaluate("name => goTo(name)", moment)
                self.assertEqual(self.page.evaluate(broken), [], f"{screen}, {moment}")
            self.page.evaluate("goTo('rebuild')")
            for window in windows:
                self.page.evaluate("([name, argument]) => { ACTIONS[name](argument) }", window.split("-") if "-" in window else [window, ""])
                self.assertTrue(self.page.evaluate("dialog.open"))
                self.assertEqual(self.page.evaluate(broken), [])
            self.page.evaluate("ACTIONS.new(); $('[name=subject]').value = 'coffre'; dialog.querySelector('.primary').click()")
            self.assertIn("coffre", self.page.inner_text("dialog"))
            self.assertEqual(self.page.evaluate(broken), [])
            self.page.evaluate("dialog.close(); ACTIONS.console()")
            self.assertEqual(self.page.evaluate(broken), [])
        self.assertEqual(self.errors, [])

    def test_objet_neuf(self):
        """Ni passe, ni événement, ni critique, et deux propositions seulement : les trois écrans s'affichent quand même."""
        for screen in ("pipeline", "graphe", "atelier"):
            self.open(screen)
            self.page.evaluate("""() => {
                Object.assign(data, { passes: [], events: [], critiques: [], views: [], heroes: data.heroes.slice(0, 2) })
                Object.assign(data.run, { pass: 0, model: false, hero: 1 })
                app.innerHTML = ''
                render()
            }""")
            self.assertIn("Aucune passe", self.page.inner_text("#app"))
            self.assertEqual(self.page.locator("[src*=p3], [src*=r0]").count(), 0)
        self.assertEqual(self.errors, [])

    def test_etat_conserve(self):
        """Redessiner la page garde l'étape dépliée et le focus ; saisir un réglage ne fait pas perdre le clic suivant."""
        page = self.page
        self.open("pipeline")
        page.click("[data-a=expand-0]")
        page.focus("[data-a=logs]")
        page.keyboard.press("Enter")
        self.assertTrue(page.is_visible(".console"))
        self.assertTrue(page.is_visible(".detail >> nth=0"))
        self.assertEqual(page.evaluate("document.activeElement.dataset.a"), "logs")
        page.keyboard.press("Enter")

        page.select_option("#stepSelect", "0")
        page.fill(".inline [name=count]", "5")
        page.click("[data-a=stop]")
        self.assertTrue(page.evaluate("dialog.open"))
        self.assertEqual(page.evaluate("data.settings.count"), 5)  # un nombre, pas du texte
        page.click("[data-a=halt]")
        page.click("[data-a=resume]")
        self.assertEqual(page.evaluate("runStatus()"), "running")
        self.assertEqual(self.errors, [])

    def test_questions(self):
        """De la connexion à Flow à la reconstruction : la page montre chaque attente et transmet chaque réponse."""
        page = self.page
        page.clock.install()
        self.open("pipeline")
        page.evaluate("window.sent = []; const real = send; send = (name, content) => { sent.push([name, content]); real(name, content) }; goTo('login')")

        def answer(*clicks):
            self.assertIn("À toi", page.title())
            page.click(".notice [data-a=answer]")
            for action in clicks:
                page.click(f"dialog [data-a={action}]")
            return page.evaluate("sent.at(-1)")

        self.assertEqual(answer("reply-login")[0], "login")
        self.assertEqual(answer("pick-5", "keep"), ["hero", {"number": 5}])
        self.assertEqual(answer("reply-drive")[0], "drive")
        self.assertEqual(page.title(), "Model Generator")
        page.clock.run_for(5000)  # le calcul du brut
        self.assertEqual(answer("face-left", "front"), ["front", {"view": "left"}])
        page.clock.run_for(5000)  # la peinture

        kept = dict.fromkeys(("front", "back", "left", "right", "top", "bottom"), 0)
        self.assertEqual(answer("redo-top", "redo-left", "redo-left", "views"), ["views", {"keep": kept, "redo": ["top"]}])
        self.assertEqual(answer("views"), ["views", {"keep": kept | {"top": 1}, "redo": []}])
        self.assertEqual(page.evaluate("[liveStep(), runStatus()]"), [3, "running"])

        page.evaluate("goTo('views'); data.views[0].attempts = []; data.views[5].attempts[0].score = 0.86; render()")
        page.click(".notice [data-a=answer]")
        self.assertTrue(page.is_disabled("[data-a=redo-front]"))  # sans essai, rien à garder
        self.assertEqual(page.locator("dialog .low").count(), 1)
        self.assertIn("Repeindre 1 vue", page.inner_text("dialog .dfoot"))
        self.assertEqual(self.errors, [])

    def test_erreur(self):
        """Une erreur se lit et se relance depuis chaque écran ; arrêter puis reprendre rend la question en attente."""
        page = self.page
        for screen in ("pipeline", "graphe", "atelier"):
            self.open(screen)
            page.evaluate("goTo('error')")
            page.click("[data-a=answer] >> nth=0" if screen != "pipeline" else "[data-a=resume] >> nth=0")
            if screen != "pipeline":
                self.assertIn("Flow est resté inaccessible", page.inner_text("dialog"))
                page.click("dialog [data-a=resume]")
            self.assertEqual(page.evaluate("runStatus()"), "running")
        self.open("pipeline")
        page.evaluate("goTo('drive')")
        page.click("[data-a=stop]")
        page.click("[data-a=halt]")
        self.assertEqual(page.locator(".notice").count(), 0)
        page.click("[data-a=resume]")
        self.assertEqual(page.evaluate("data.steps[1].question"), "drive")
        self.assertTrue(page.is_visible(".notice"))
        self.assertEqual(self.errors, [])

    def test_repartir(self):
        """Les passes suivantes disparaissent partout, et le message n'est pas interprété comme du HTML."""
        page = self.page
        self.open("atelier")
        page.click("[data-a=pass-3]")
        page.click("[data-a=restart]")
        page.fill("[name=message]", "Affine la <i id=intrus>lame</i>")
        page.click("dialog .primary")
        self.assertEqual(page.locator(".film button").count(), 3)
        self.assertEqual(page.locator("[data-a=download]").count(), 0)  # le modèle livré est archivé
        for screen in ("graphe", "pipeline"):
            page.evaluate("name => location.hash = name", screen)
            page.wait_for_selector("." + screen.replace("graphe", "graph"))
            self.assertIn("003", page.inner_text("#app"))
            self.assertEqual(page.locator("#intrus").count(), 0)
        self.assertIn("<i id=intrus>", page.inner_text(".feed"))
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
