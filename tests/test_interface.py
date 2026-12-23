"""L'interface de démonstration dans un vrai Chrome : uv run tests/lancer.py interface"""

import base64
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

import config
import settings
from services import flow

PAGE = config.ROOT / "interface"
SCREENS = ("pipeline", "suivi", "atelier")
STATE = "[runStatus(), liveStep()]"


class Interface(unittest.TestCase):
    def setUp(self):
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch(channel="chrome", args=["--enable-unsafe-swiftshader"])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1440, "height": 900})
        self.page.set_default_timeout(10_000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda message: message.type == "error" and self.errors.append(message.text))

    def open(self, moment, screen="pipeline"):
        self.page.goto("about:blank")
        self.page.goto(f"{(PAGE / 'demo.html').as_uri()}#{screen}")
        self.page.evaluate("name => goTo(name)", moment)

    def state(self):
        return self.page.evaluate(STATE)

    def answer(self, *clicks):
        """Ouvre la question de la carte en cours, puis clique dans la fenêtre."""
        self.page.click(".live [data-a=answer]")
        for action in clicks:
            self.page.click(f"dialog [data-a={action}]")

    def test_boutons(self):
        """Chaque bouton de chaque écran et de chaque fenêtre mène à une action et à une icône qui existent."""
        broken = """[
            ...[...document.querySelectorAll('[data-a]')].map(b => b.dataset.a).filter(a => !(a.match(/^\\w+/)[0] in ACTIONS)),
            ...[...document.querySelectorAll('svg')].filter(svg => svg.textContent === 'undefined').map(svg => svg.parentElement.outerHTML),
        ]"""
        windows = [
            "new", "files", "history", "critique", "gallery", "series", "faces", "stop", "restart", "viewer", "viewer-raw", "viewer-1", "report", "compare", "projects", "newProject", "openFolder",
            "paths", "relocate", "storage", "drive", "rename", "duplicate", "trash", "discard", "services", "importHero", "importRaw", "image-r1", *(f"{name}-{i}" for name in ("stepMenu", "rerun") for i in range(4)),
        ]
        self.open("multi")
        for moment in self.page.evaluate("Object.keys(MOMENTS)"):
            for screen in SCREENS:
                self.page.evaluate("([name, screen]) => { location.hash = screen; goTo(name) }", [moment, screen])
                self.page.evaluate("() => { if (data.asset) for (const i of [0, 1, 2, 3]) { panels().opened.add(i); panels().settings.add(i) } render() }")
                self.assertEqual(self.page.evaluate(broken), [], f"{screen}, {moment}")
        self.open("rebuild", "atelier")
        for window in windows:
            self.page.evaluate("([name, argument]) => { ACTIONS[name](argument) }", window.split("-") if "-" in window else [window, ""])
            self.assertTrue(self.page.evaluate("dialog.open"), window)
            self.assertEqual(self.page.evaluate(broken), [], window)
        self.page.evaluate("dialog.close(); ACTIONS.console()")
        self.assertEqual(self.page.evaluate(broken), [])
        self.assertEqual(self.errors, [])

    def test_largeurs(self):
        """Rien ne sort du cadre et la page occupe toute la largeur, du téléphone au grand écran."""
        outside = """() => [...document.querySelectorAll('header, nav, footer, .stage, .stepTitle, .detail, .work, .studio, .metrics, .actionbar, .atop, button')]
            .filter(e => e.clientWidth && getComputedStyle(e).visibility !== 'hidden' && (e.scrollWidth - e.clientWidth > 2 || e.getBoundingClientRect().right > innerWidth + 1))
            .filter(e => !e.closest('.film, .console')).map(e => e.className + ' ' + (e.dataset.a ?? ''))"""
        self.open("multi")
        for width, height in ((360, 740), (390, 844), (768, 1024), (1280, 720), (1920, 1080)):
            self.page.set_viewport_size({"width": width, "height": height})
            for screen in SCREENS:
                for moment in ("multi", "ready", "views", "long", "missing", "done"):
                    self.page.evaluate("([name, screen]) => { location.hash = screen; goTo(name) }", [moment, screen])
                    self.assertEqual(self.page.evaluate(outside), [], f"{width}, {screen}, {moment}")
            if width < 900:
                self.page.evaluate("location.hash = 'pipeline'")
                self.assertGreater(self.page.evaluate("$('.stage').offsetWidth"), width * 0.85)
                self.assertFalse(self.page.is_visible(".library"))
                self.page.click(".drawerButton")
                self.page.wait_for_selector(".library.open [data-a=new]")
                self.page.keyboard.press("Escape")
                self.assertEqual(self.page.locator(".library.open").count(), 0)
        self.assertEqual(self.errors, [])

    def test_objet_neuf(self):
        """Sans objet, puis sans passe ni critique ni référence : les trois écrans s'affichent quand même."""
        for screen in SCREENS:
            self.open("empty", screen)
            self.assertIn("Aucun travail" if screen == "suivi" else "Ton premier objet", self.page.inner_text("main"))
        self.open("bare", "atelier")
        self.assertIn("Aucune passe", self.page.inner_text("#app"))
        self.open("draft")
        self.assertTrue(self.page.is_disabled("[data-a=start-0]"))
        self.assertIn("Ajoute une description", self.page.inner_text(".live"))
        self.open("blocked")
        self.page.click("[data-a=prerequisite-0]")
        self.assertEqual(self.page.evaluate("document.activeElement.closest('.stage').id"), "step0")
        self.assertEqual(self.errors, [])

    def test_etat_conserve(self):
        """Redessiner la page garde l'étape dépliée, le focus et la saisie ; changer d'objet ne mélange pas les textes."""
        page = self.page
        self.open("multi")
        page.click("[data-a=expand-0] >> nth=0")
        page.focus("[data-a=logs]")
        page.keyboard.press("Enter")
        self.assertTrue(page.is_visible(".console"))
        self.assertTrue(page.is_visible("#step0 .detail"))
        self.assertEqual(page.evaluate("document.activeElement.dataset.a"), "logs")

        self.open("twins")
        page.fill("[name=description]", "")
        page.type("[name=description]", "Coffre en")
        page.evaluate("render()")
        page.keyboard.type(" chêne")
        self.assertEqual(page.evaluate("data.asset.description"), "Coffre en chêne")
        self.assertEqual(page.evaluate("document.activeElement.name"), "description")
        page.click(".objectRow >> nth=1 >> .asset")
        self.assertNotIn("chêne", page.inner_text("main"))
        page.click(".objectRow >> nth=0 >> .asset")
        self.assertEqual(page.input_value("[name=description]"), "Coffre en chêne")

        page.click("[data-a=settings-0]")
        page.fill(".inline [name=count]", "5")
        page.click("[data-a=start-0]")  # le premier clic après la saisie compte
        self.assertEqual(self.state(), ["running", 0])
        self.assertEqual(page.evaluate("data.asset.settings.count"), 5)  # un nombre, pas du texte
        self.assertEqual(self.errors, [])

    def test_reglages(self):
        """Chaque objet a ses réglages, verrouillés après le départ ; les menus s'utilisent au clavier."""
        page = self.page
        self.open("twins")
        self.assertEqual(page.locator("select").count(), 0)
        page.click("[data-a=settings-0]")
        page.click("#model")
        page.keyboard.press("End")
        page.keyboard.press("Enter")
        self.assertIn("2 Lite", page.inner_text("#model"))
        page.click("[data-a=adjust-count-Plus]")
        self.assertEqual(page.evaluate("data.assets.map(a => a.settings.model)"), ["Nano Banana 2 Lite", "Nano Banana 3"])
        page.click("#model")
        page.keyboard.press("Escape")
        self.assertEqual(page.evaluate("document.activeElement.id"), "model")

        page.click("[data-a=expand-3] >> nth=0")
        page.click("[data-a=settings-3]")
        page.click(".limits summary")
        self.assertIn("71 %", page.inner_text(".quotas"))
        choice = "(({ agent, agentModel, effort }) => [agent, agentModel, effort])(data.asset.settings)"
        page.click(".agent button:has-text('Claude')")
        self.assertEqual(page.evaluate(choice), ["Claude", "claude-opus-5-6", "high"])
        page.click("#effort")
        page.click("#options button:has-text('max')")
        page.click("#agentModel")
        page.click("#options button:has-text('Sonnet 5.6')")
        self.assertEqual(page.evaluate(choice), ["Claude", "claude-sonnet-5-6", "max"])  # le niveau existe aussi là : gardé
        page.click(".agent button:has-text('Gemini')")
        self.assertEqual(page.evaluate(choice), ["Gemini", "gemini-4-neon", "high"])  # Gemini n'a pas « max »
        page.click("#effort")
        self.assertEqual(page.locator("#options button").all_inner_texts(), ["low", "medium", "high", "xhigh"])
        page.keyboard.press("Escape")
        self.assertIn("indisponibles", page.inner_text(".quotas"))
        catalog = {label: config.AGENT_MODELS[key] for key, label in settings.AGENTS.items()}
        alone, joined = (flow.message("un <coffre>", with_references, 1, 4) for with_references in (False, True))
        self.assertEqual(page.evaluate("[0, 2].map(n => messageFor('un <coffre>', n, 4))"), [alone, joined])
        self.assertEqual(page.evaluate("data.agents"), json.loads(json.dumps(catalog)))  # la démo suit config.py

        self.open("raw")
        page.click("[data-a=settings-1]")
        self.assertEqual(page.locator("#step1 .settingsGrid :is(input, .picker, .segments)").count(), 0)
        self.assertIn("1000000", page.inner_text("#step1 .settingsGrid"))
        self.assertEqual(self.errors, [])

    def test_brut_local_ou_colab(self):
        """L'interrupteur change le lieu du calcul, les réglages utiles, et la question Drive disparaît."""
        page = self.page
        self.open("ready")
        page.evaluate("stage(data.asset, 0, 'done'); stage(data.asset, 1, 'ready'); panels().opened.add(1); render()")
        page.click("[data-a=settings-1]")
        fields = lambda: page.evaluate("[...document.querySelectorAll('#step1 .setting')].map(e => e.classList[1])")
        self.assertEqual(fields(), ["whereField", "gpuField", "qualityField", "textureField", "facesField"])
        page.click("[data-a=choose-where-0]")
        self.assertEqual(fields(), ["whereField", "qualityField"])
        self.assertEqual(page.evaluate("[summary(1), tool(data.asset)]"), ["Cette machine · 1024", "GPU local"])
        page.click("[data-a=start-1]")
        self.assertEqual(self.state(), ["running", 1])
        self.assertIn("Allègement", page.inner_text("#step1 .tasklist"))
        page.click("#step1 [data-a=stop]")
        self.assertNotIn("Colab", page.inner_text("dialog"))
        self.assertEqual(self.errors, [])

    def test_recommencer(self):
        """Annuler laisse tout intact ; confirmer archive l'étape et sa suite, avec les nouveaux réglages."""
        page = self.page
        self.open("done")
        page.click("[data-a=stepMenu-2]")
        page.click("[data-a=rerun-2]")
        self.assertIn("Reconstruction", page.inner_text(".affected"))
        self.assertNotIn("Brut 3D", page.inner_text(".affected"))
        page.click("dialog [data-a=choose-clay-0]")
        page.evaluate("render()")  # la page est redessinée derrière la fenêtre
        page.click("dialog .dfoot [data-a=close]")
        self.assertEqual(self.state(), ["done", -1])
        self.assertIn("Argile 2K", page.evaluate("summary(2)"))
        page.click("[data-a=stepMenu-2]")
        page.click("[data-a=rerun-2]")
        page.click("dialog [data-a=choose-clay-0]")
        page.click("[data-a=again]")
        self.assertEqual(self.state(), ["waiting", 2])
        self.assertEqual(page.evaluate("[data.asset.settings.clay, data.asset.passes.length, data.asset.run.hero]"), ["1024", 0, 2])
        self.assertEqual(self.errors, [])

    def test_creation(self):
        """Une virgule fait partie du nom, un collage crée plusieurs lignes, deux noms identiques restent distincts."""
        page = self.page
        self.open("empty")
        page.click("main [data-a=new]")
        names = page.locator("dialog [name=subject]")
        names.first.focus()
        page.evaluate("""() => {
            const clipboardData = new DataTransfer()
            clipboardData.setData('text', 'Coffre, bois peint\\nCanon\\n\\nCanon')
            document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }))
        }""")
        self.assertEqual(names.count(), 3)
        page.locator(".object [type=file]").first.set_input_files([PAGE / "media/p1.webp", PAGE / "media/p2.webp"])
        page.click(".refstrip button >> nth=0")
        page.click("[data-a=addObject]")
        page.locator(".remove").last.click()
        page.click("dialog .primary")
        self.assertEqual(page.evaluate("data.assets.map(a => a.name)"), ["Coffre, bois peint", "Canon", "Canon"])
        self.assertEqual(page.evaluate("new Set(data.assets.map(displayName)).size"), 3)
        self.assertEqual(page.evaluate("data.asset.references.map(r => r.name)"), ["p2.webp"])
        self.assertEqual(page.evaluate("data.assets.map(a => runStatus(a))"), ["draft"] * 3)  # rien n'est lancé
        self.assertEqual(self.errors, [])

    def test_vues(self):
        """Une vue faible, sans score ou absente est montrée en premier, jamais repeinte d'office."""
        page = self.page
        self.open("exceptions")
        self.answer()
        self.assertEqual(page.locator("dialog figcaption b").all_inner_texts()[:4], ["Gauche", "Dessus", "Dessous", "Avant"])
        self.assertEqual(page.locator("dialog .low").count(), 3)
        page.click("dialog [data-a=clay-bottom]")  # rien à comparer : toujours l'argile, sans erreur
        self.assertTrue(page.is_disabled("dialog [data-a=views]"))
        page.click("dialog [data-a=redo-bottom]")
        self.assertIn("Repeindre 1 vue", page.inner_text("dialog .dfoot"))
        page.click("dialog [data-a=views]")
        self.assertEqual(page.evaluate("data.asset.views.map(v => v.attempts.length)"), [1] * 6)
        self.assertEqual(self.errors, [])

    def test_dupliquer(self):
        page = self.page
        self.open("rebuild")
        page.click("h1 ~ [data-a^=manage]")
        page.click("dialog [data-a=duplicate]")
        page.click("dialog [data-a=copyStep-3]")
        self.assertEqual(page.evaluate("data.assets.map(a => [a.name, runStatus(a), liveStep(a)])"), [["Robot guerrier", "running", 3], ["Robot guerrier · copie", "ready", 3]])
        self.open("raw")
        page.click("h1 ~ [data-a^=manage]")
        page.click("dialog [data-a=duplicate]")
        self.assertEqual(page.locator("dialog [data-a^=copyStep]:enabled").count(), 2)
        self.assertEqual(self.errors, [])

    def test_suivi(self):
        """Le badge compte ce qui demande une intervention ; la file se réordonne et se vide sans perdre d'objet."""
        page = self.page
        self.open("multi", "suivi")
        self.assertEqual(page.inner_text("nav b"), "3")  # deux choix et un échec
        self.assertEqual(page.locator(".workGroup").evaluate_all("groups => groups.map(g => g.className.split(' ')[1])"), ["waiting", "running", "queued", "error", "done"])
        queue = page.evaluate("data.queue")
        page.click(".queued [data-a^=down]:enabled")
        self.assertEqual(page.evaluate("data.queue"), queue[::-1])
        page.click(".queued [data-a^=removeQueue] >> nth=0")
        self.assertEqual(page.evaluate("data.queue"), queue[:1])
        self.assertEqual(page.evaluate("runStatus(findAsset(%r))" % queue[1]), "ready")
        page.click("#projectFilter")
        page.get_by_role("option", name="Ruines antiques").click()
        self.assertEqual(page.locator(".workGroup").count(), 1)
        page.evaluate("location.hash = 'graphe'")  # ancienne adresse
        page.wait_for_function("location.hash === '#suivi'")
        self.assertEqual(self.errors, [])

    def test_repartir(self):
        """Les passes suivantes disparaissent partout, et le message n'est pas interprété comme du HTML."""
        page = self.page
        self.open("done", "atelier")
        page.click("[data-a=pass-7]")
        page.click("[data-a=restart]")
        page.evaluate("data.asset.run.pass = 8; render()")  # une passe arrive pendant la saisie
        self.assertEqual(page.evaluate("shownPass"), 8)
        self.assertIn("07", page.inner_text("#dialogTitle"))
        self.assertEqual(page.input_value("dialog [name=pass]"), "7")
        page.click("[data-a=close]")
        page.click("[data-a=pass-3]")
        page.click("[data-a=restart]")
        page.fill("[name=message]", "Affine la <i id=intrus>lame</i>")
        page.click("dialog .primary")
        self.assertEqual(page.locator(".film button").count(), 3)
        self.assertEqual(page.locator("[data-a=download]").count(), 0)  # le modèle livré est archivé
        for screen in ("suivi", "pipeline"):
            page.evaluate("name => location.hash = name", screen)
            page.wait_for_selector(":root." + screen)
            self.assertIn("003", page.inner_text("main"))
        self.assertIn("<i id=intrus>", page.inner_text("footer"))
        self.assertEqual(page.locator("#intrus").count(), 0)
        self.assertEqual(self.errors, [])

    def test_comparaison(self):
        """Deux modèles côte à côte : tourner l'un tourne l'autre tant que les caméras sont liées."""
        page = self.page
        self.open("done", "atelier")
        page.click("[data-a=compare]")
        page.wait_for_function("viewers.length === 2")
        poses = "viewers.map(v => v.pose().position.map(x => +x.toFixed(3)))"
        start = page.evaluate(poses)[0]
        page.focus(".pair canvas")
        page.keyboard.press("ArrowLeft")
        a, b = page.evaluate(poses)
        self.assertEqual(a, b)
        self.assertNotEqual(a, start)
        page.click("[data-a=linked]")
        page.focus(".pair canvas")
        page.keyboard.press("ArrowLeft")
        a, b = page.evaluate(poses)
        self.assertNotEqual(a, b)
        page.click("[data-a=close]")
        page.wait_for_function("viewers.length === 0")
        self.assertEqual(self.errors, [])

    def test_gestion(self):
        """La démo suit les mêmes règles : un groupe part avec ou sans ses variantes, et une reprise se restaure."""
        page = self.page
        self.open("multi")
        names = "data.assets.filter(a => a.trashed).map(a => a.name)"
        page.evaluate("ACTIONS.manage(data.assets.find(a => a.group).slug)")
        page.click("dialog [data-a=discard]")
        self.assertIn("2 variantes", page.inner_text("dialog"))
        page.click("dialog [data-a=remove]")
        self.assertEqual(page.evaluate(names), ["Gardiens"])
        page.click("[data-a=trash]")
        page.click("dialog [data-a^=restore-]")
        self.assertEqual(page.evaluate("library().filter(a => a.parent === data.asset.slug).length"), 2)
        page.evaluate("ACTIONS.manage(data.asset.slug)")
        page.click("dialog [data-a=discard]")
        page.click("dialog [data-a=remove-all]")
        self.assertEqual(page.evaluate(names), ["Gardiens", "Golem de forge", "Garde de porcelaine"])

        self.open("done")
        page.evaluate("command('rerun', { step: 2, settings: data.asset.settings })")
        self.assertEqual(self.state(), ["waiting", 2])
        page.evaluate("ACTIONS.history()")
        page.click("dialog [data-a^=archive-]")
        self.assertIn("Vues de détail", page.inner_text("dialog"))
        page.click("dialog .primary")
        self.assertEqual((self.state(), page.evaluate("data.asset.passes.length")), (["done", -1], 8))
        page.evaluate("ACTIONS.drive()")
        page.click("dialog [data-a=cleanDrive]")
        page.wait_for_function("!dialog.open")
        self.assertEqual(page.evaluate("onDrive.map(one => one.name)"), ["Bélier cuirassé"])
        self.assertEqual(self.errors, [])

    def test_gpu_a_verifier(self):
        """Colab reste en pause jusqu'à ce que l'utilisateur dise avoir vérifié."""
        page = self.page
        self.open("gpu", "suivi")
        self.assertIn("Colab en pause", page.inner_text(".workGroup.queued"))
        self.assertEqual(page.get_attribute("[role=alert] a", "href"), "https://colab.research.google.com/")
        page.click("[role=alert] [data-a=continue]")
        self.assertEqual(page.locator(".suivi [role=alert]").count(), 0)
        self.assertEqual(self.errors, [])

    def test_import(self):
        """Un fichier importé est vérifié, remplace son étape et respecte ce qui manque."""
        page = self.page
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        Image.new("RGB", (40, 30), "red").save(root / "opaque.png")
        Image.new("RGBA", (40, 30), (0, 0, 0, 0)).save(root / "cut.png")
        (root / "faux.png").write_bytes(b"non")
        (root / "faux.glb").write_bytes(b"glTF mais pas un modele")
        self.open("draft")
        (root / "raw.glb").write_bytes(base64.b64decode(page.evaluate("modelBytes().then(() => window.robotGLB)")))

        def choose(step, action, name):
            page.click(f"[data-a=stepMenu-{step}]")
            page.click(f"dialog [data-a={action}]")
            page.set_input_files("#importFile", root / name)
            page.wait_for_function("!['', 'Vérification…'].includes($('#importNote').textContent)")
            return page.inner_text("#importNote")

        for step, action, name in ((0, "importHero", "faux.png"), (1, "importRaw", "faux.glb")):
            self.assertIn("n’est pas", choose(step, action, name))
            self.assertTrue(page.is_disabled("dialog .primary"))
            page.click("[data-a=close]")

        self.assertIn("manquera un héros", choose(1, "importRaw", "raw.glb"))
        page.wait_for_selector("#importPreview canvas")
        page.click("dialog .primary")
        self.assertEqual(self.state(), ["draft", 0])  # le brut est là, les vues attendent un héros
        self.assertIn("Déjà détourée", choose(0, "importHero", "cut.png"))
        page.click("dialog .primary")
        self.assertEqual(self.state(), ["ready", 2])  # ni détourage ni Colab, et rien ne démarre
        self.assertEqual(page.evaluate("data.asset.run.raw.name"), "raw.glb")

        self.open("done")
        self.assertIn("détourage suivra", choose(0, "importHero", "opaque.png"))
        self.assertIn("Brut 3D · Vues de détail · Reconstruction", page.inner_text(".affected"))
        self.assertIn("Rien ne démarre", page.inner_text(".affected"))
        page.click("dialog .primary")
        self.assertEqual(self.state(), ["ready", 0])
        self.assertEqual(page.evaluate("[data.asset.passes.length, data.asset.heroes.length]"), [0, 9])  # les anciennes propositions restent
        self.assertEqual(self.errors, [])
