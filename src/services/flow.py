"""Images avec l'agent de Google Flow, dans un Chrome dédié piloté par Playwright (fenêtre réduite).

Pas de `locator.click()`, qui ramène la fenêtre devant : `dispatch_event("click")` partout, sauf pour importer un fichier.
"""

import fcntl
import io
import itertools
import os
import re
import signal
import subprocess
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from difflib import SequenceMatcher
from pathlib import Path

from PIL import Image
from playwright.sync_api import Browser, Error, Locator, Page, sync_playwright

import config
import link

URL = "https://flow.google.com/"
CDP = f"http://127.0.0.1:{config.CHROME_PORT}"
LOGIN_MAX_WAIT_S = 300
IMAGES_MAX_WAIT_S = 180  # une image arrive environ 25 s après l'envoi, même avec plusieurs sessions en parallèle
QUIET_MAX_WAIT_S = 20  # sans nouvelle image ni réponse, les sessions sont relues

PROMPT_BOX = "flow-base-prompt-box"
PANEL = "flow-agent-panel"
OVERLAY = ".cdk-overlay-container"


@contextmanager
def open_page() -> Iterator[Page]:
    """Un onglet Flow connecté au compte Google, dans une fenêtre réduite, fermé à la fin.

    « Arrêter » ferme l'onglet et quitte aussitôt, sans KeyboardInterrupt : reçu pendant un échange avec Chrome, il casse Playwright,
    qui laisse alors l'onglet ouvert ou ne rend plus jamais la main.
    """
    target, opening, asked = None, False, False

    def leave() -> None:
        if target:
            _close_tab(target)
        os._exit(130)

    def stop(*_) -> None:
        nonlocal asked
        asked = True
        if not opening:  # sinon juste après : l'onglet existe peut-être, sans qu'on sache lequel
            leave()

    previous = signal.signal(signal.SIGINT, stop)
    try:
        with sync_playwright() as playwright:
            with open(__file__) as lock:  # deux objets qui ouvrent un onglet au même instant se prendraient celui de l'autre
                fcntl.flock(lock, fcntl.LOCK_EX)
                _start_chrome()
                opening = True
                page, target = _new_tab(playwright.chromium.connect_over_cdp(CDP))
                opening = False
                if asked:
                    leave()
            try:
                page.wait_for_load_state("domcontentloaded")
                yield page
            finally:
                _close_tab(target)
    finally:
        signal.signal(signal.SIGINT, previous)


def _close_tab(target: str) -> None:
    with suppress(OSError), urllib.request.urlopen(f"{CDP}/json/close/{target}", timeout=5):
        pass


def generate(page: Page, requests: list[tuple[str, list[Path]]], models: list[str]) -> Iterator[tuple[int, Image.Image, str | None, str]]:
    """Une image carrée par demande (prompt, images jointes), dès qu'elle est prête.

    Rend (indice de la demande, image, modèle réellement utilisé, message envoyé) ; le modèle est None si Flow ne le dit pas.
    Des demandes au même texte sont interchangeables : leurs images prennent les premiers indices libres.

    Un projet Flow neuf, puis une session de l'agent par demande : elles génèrent en parallèle. Flow peut en oublier.
    `models` : le modèle voulu, puis ceux de repli si son quota est épuisé. Les images jointes ont des noms distincts.
    """
    _new_project(page)
    _image_settings(page, models[0])
    files = list(dict.fromkeys(file for _, references in requests for file in references))
    if files:
        _upload(page, files)
    messages = [message(prompt, bool(references), n, len(requests)) for n, (prompt, references) in enumerate(requests, start=1)]
    for text, (_, references) in zip(messages, requests):
        _new_session(page)
        for reference in references:
            _attach(page, reference.name)
        _send(page, text)
    for n, image, model in _collect(page, [prompt for prompt, _ in requests], models[1:]):
        yield n, image, model, messages[n]


def _start_chrome() -> None:
    if _chrome_ready():
        return
    link.event("Flow", "Lancement de Chrome (profil dédié à Flow)")
    subprocess.Popen(
        [
            config.CHROME, f"--remote-debugging-port={config.CHROME_PORT}", f"--user-data-dir={config.CHROME_PROFILE}",
            "--no-first-run", "--no-default-browser-check", "--no-startup-window",
            # Sans ces options, Chrome ne dessine plus une fenêtre cachée et la page se fige.
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling",
            *(["--ozone-platform=x11"] if os.environ.get("DISPLAY") else []),  # même problème sous Wayland
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    deadline = time.monotonic() + 20
    while not _chrome_ready():
        if time.monotonic() > deadline:
            raise RuntimeError(f"Chrome ne répond pas sur le port {config.CHROME_PORT}.")
        time.sleep(0.3)


def _chrome_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{CDP}/json/version", timeout=1):
            return True
    except OSError:
        return False


def _new_tab(browser: Browser) -> tuple[Page, str]:
    """L'onglet, et son identifiant pour Chrome."""
    # --start-minimized est ignoré sous Linux ; une fenêtre créée réduite par CDP ne prend pas le focus.
    with browser.contexts[0].expect_page() as created:
        target = browser.new_browser_cdp_session().send(
            "Target.createTarget", {"url": URL, "newWindow": True, "background": True, "windowState": "minimized"}
        )
    return created.value, target["targetId"]


def _new_project(page: Page) -> None:
    page.goto(URL, wait_until="domcontentloaded")
    new_project = page.locator("button.projects-grid-new-project-button").first
    deadline = time.monotonic() + LOGIN_MAX_WAIT_S
    warned = False
    while not new_project.is_visible():
        if not warned and ("accounts.google.com" in page.url or "/about" in page.url):
            link.event("Flow", "Connexion à Google demandée", level="warning")
            link.waiting("login")  # sans réponse à attendre : la connexion se voit d'ici
            _show_window(page)
            warned = True
        if time.monotonic() > deadline:
            raise RuntimeError(f"Accueil de Flow inaccessible ({page.url}).")
        page.wait_for_timeout(500)
    link.waiting(None)
    new_project.dispatch_event("click")
    page.wait_for_url("**/project/**")
    # Le panneau latéral garde l'état du projet précédent.
    opened = page.locator(_button("right_panel_close"))
    closed = page.locator("button:has(mat-icon:text-is('right_panel_open'))")
    switch = page.locator(f"{PROMPT_BOX} button.switch")  # panneau fermé : mode agent, sans lequel il ne s'ouvre pas
    opened.or_(closed).or_(switch).first.wait_for()
    if not opened.is_visible():
        if switch.get_attribute("aria-pressed") != "true":
            switch.dispatch_event("click")
        closed.first.dispatch_event("click")
        opened.wait_for()


def _button(icon: str) -> str:
    """Un bouton du panneau latéral, par son icône : les libellés dépendent de la langue."""
    return f"{PANEL} button:has(mat-icon:text-is('{icon}'))"


def _show_window(page: Page) -> None:
    session = page.context.new_cdp_session(page)
    window = session.send("Browser.getWindowForTarget")["windowId"]
    session.send("Browser.setWindowBounds", {"windowId": window, "bounds": {"windowState": "normal"}})
    page.bring_to_front()


def _image_settings(page: Page, model: str) -> None:
    """Réglages d'image de l'agent, propres à chaque projet : modèle, format carré, une image par prompt."""
    page.locator(_button("settings_2")).first.dispatch_event("click")
    page.locator(f"{PANEL} button.image-defaults-row").first.dispatch_event("click")

    # Fin de libellé exacte : « Nano Banana 2 » ne doit pas choisir « Nano Banana 2.1 ».
    option = page.locator(f"{PANEL} label.radio-option", has_text=re.compile(rf"{re.escape(model)}\s*$")).first
    option.dispatch_event("click")
    page.locator(f"{PANEL} button.aspect-ratio-menu-trigger").first.dispatch_event("click")
    page.locator(f"{OVERLAY} button[role=menuitemradio]", has_text=re.compile(r"^\s*1:1")).first.dispatch_event("click")
    page.locator(f"{PANEL} button[role=radio]", has_text=re.compile(r"^\s*x1\s*$")).first.dispatch_event("click")

    back = page.locator(_button("arrow_back")).first
    for _ in range(2):  # réglages d'image → réglages de l'agent → projet
        back.dispatch_event("click")
        page.wait_for_timeout(500)


def _upload(page: Page, files: list[Path]) -> None:
    """Importe toutes les images dans le projet, en une fois. L'envoi continue en arrière-plan."""
    page.locator(f"{PROMPT_BOX} button.add-menu-trigger").first.dispatch_event("click")
    with page.expect_file_chooser() as chooser:
        page.locator(f"{OVERLAY} button.sidebar-upload-btn").first.click()  # le sélecteur de fichiers exige un vrai clic
    chooser.value.set_files(files)
    page.locator(f"{OVERLAY} button.asset-item").first.wait_for()
    page.keyboard.press("Escape")
    page.locator(f"{OVERLAY} button.asset-item").first.wait_for(state="hidden")


def _open_history(page: Page) -> None:
    create = page.locator(f"{PANEL} button.create-session-button")
    if not create.is_visible():
        page.locator(_button("forum")).first.dispatch_event("click")
        create.wait_for()


def _new_session(page: Page) -> None:
    _open_history(page)
    create = page.locator(f"{PANEL} button.create-session-button")
    create.dispatch_event("click")
    create.wait_for(state="hidden")


def _attach(page: Page, name: str) -> None:
    """Joint au message une image déjà importée."""
    items = page.locator(f"{OVERLAY} button.asset-item")
    thumbnails = page.locator(f"{PROMPT_BOX} img")
    before = thumbnails.count()
    page.locator(f"{PROMPT_BOX} button.add-menu-trigger").first.dispatch_event("click")
    page.locator(f"{OVERLAY} input.search-input").first.fill(name)  # sélectionne l'image ; un clic la désélectionnerait
    selected = page.locator(f"{OVERLAY} button.asset-item-active", has_text=name, has_not=page.locator("mat-spinner"))
    selected.wait_for(timeout=60_000)  # fin de son importation
    page.locator(f"{OVERLAY} button.detail-add-to-prompt-btn:enabled").first.dispatch_event("click")
    deadline = time.monotonic() + 20
    while thumbnails.count() <= before:
        if time.monotonic() > deadline:
            raise RuntimeError(f"Flow n'a pas joint l'image {name}.")
        page.wait_for_timeout(50)
    if items.count():
        page.keyboard.press("Escape")
    items.first.wait_for(state="hidden")


def message(prompt: str, with_references: bool, number: int | str, count: int | str) -> str:
    """Tout ce que Flow reçoit. Le numéro distingue les sessions, même si leurs prompts sont identiques."""
    return (
        f"{_mark(number, count)} Generate exactly 1 image now with the prompt below, verbatim: do not rewrite, shorten or extend it, "
        "and do not ask questions."
        + (" Give the attached images as references." if with_references else "")
        + "\n\n" + prompt
    )


def _mark(number: int | str, count: int | str) -> str:
    return f"Request {number} of {count}."


def _send(page: Page, message: str) -> None:
    editor = page.locator(f"{PROMPT_BOX} div.ProseMirror").first
    editor.focus()
    for n, line in enumerate(message.split("\n")):
        if n:
            page.keyboard.press("Shift+Enter")
        if line:
            page.keyboard.insert_text(line)
    page.locator(f"{PROMPT_BOX} button.generate-icon-button:enabled").first.press("Enter")  # ignore un clic JavaScript
    editor.filter(has_text=re.compile(r"\S")).wait_for(state="hidden")  # un message non envoyé suivrait dans la session suivante


def _collect(page: Page, prompts: list[str], fallbacks: list[str]) -> Iterator[tuple[int, Image.Image, str | None]]:
    """Rend chaque image dès qu'elle est prête, reliée à son prompt : elles arrivent dans le désordre."""
    reuse_button = "button:has(mat-icon:text-is('redo'))"  # absent des images importées
    ready = page.locator(f"flow-image-tile:has({reuse_button}) img.image[data-media-id][src]")
    editor = page.locator(f"{PROMPT_BOX} div.ProseMirror").first
    turns = itertools.count()
    settled: set[int] = set()  # sessions sans question en attente : l'agent s'est tu sans rien demander, ou a reçu sa réponse
    last_news = time.monotonic()
    seen: set[str] = set()
    found: set[int] = set()
    deadline = time.monotonic() + IMAGES_MAX_WAIT_S
    while len(found) < len(prompts):
        last_pass = time.monotonic() > deadline
        # Par identifiant et non par position : une image qui arrive décale les autres.
        for media_id, src in ready.evaluate_all("imgs => imgs.map(i => [i.dataset.mediaId, i.src])"):
            if media_id in seen:
                continue
            try:
                _clear(editor)
                tile = page.locator(f"flow-image-tile:has(img[data-media-id='{media_id}'])")
                tile.locator(reuse_button).first.dispatch_event("click")  # recopie le prompt de l'image dans l'éditeur
                editor.filter(has_text=re.compile(r"\S")).wait_for(timeout=10_000)
                text = editor.inner_text()
                _clear(editor)  # un texte laissé là revient après un changement de session, à la place du prompt de l'image suivante
                closest = prompts[_closest(text, prompts)]
                same = [n for n, prompt in enumerate(prompts) if prompt == closest]
                n = next((n for n in same if n not in found), same[0])
                if n in found:  # image en double, ou texte mal lu : relue au prochain passage, jamais écartée
                    print(f"[FLOW] Image {media_id} à relire : la demande {n + 1} a déjà la sienne")
                    continue
                image = _download(page, src)
            except (Error, RuntimeError) as error:
                print(f"[FLOW] Lecture d'une image à réessayer : {str(error).splitlines()[0]}")
                continue
            seen.add(media_id)
            found.add(n)
            last_news = time.monotonic()
            yield n, image, _model(page, tile)
        if last_pass:
            link.event("Flow", f"{len(prompts) - len(found)} image(s) manquante(s) sur {len(prompts)}, voir {page.url}", level="warning")
            return
        page.wait_for_timeout(500)
        if len(settled | found) == len(prompts):
            if time.monotonic() < last_news + QUIET_MAX_WAIT_S:
                continue
            settled.clear()  # une réponse est restée sans effet, ou une question est venue après coup
        n = _open_session(page, next(turns), len(prompts))
        if n is not None and n not in settled:
            _switch_model(page, fallbacks)
            settled.add(n)
            last_news = time.monotonic()


def _clear(editor: Locator) -> None:
    editor.fill("")
    editor.filter(has_text=re.compile(r"\S")).wait_for(state="hidden", timeout=10_000)


def _open_session(page: Page, turn: int, count: int) -> int | None:
    """Ouvre les sessions à tour de rôle : seule celle qui est ouverte montre sa question. Rend l'indice de sa demande.

    None si elle ne peut pas encore recevoir de réponse : Flow met parfois plus de 30 s à lister les sessions, et un choix fait
    pendant que l'agent écrit se perd sans message.
    """
    _open_history(page)
    sessions = page.locator(f"{PANEL} button.session-item-button")
    if not (listed := sessions.count()):
        return None
    sessions.nth(turn % listed).dispatch_event("click")
    page.wait_for_timeout(500)
    text = " ".join(page.locator(PANEL).inner_text().split())
    if text.endswith(" stop"):  # l'icône du bouton d'envoi tant que l'agent écrit, « arrow_forward » ensuite
        return None
    return next((n for n in range(count) if _mark(n + 1, count) in text), None)


def _switch_model(page: Page, fallbacks: list[str]) -> None:
    """Quota insuffisant : l'agent ne génère rien et propose d'autres modèles. Choisit le premier de `fallbacks`, s'il y a une question."""
    options = page.locator("button.option-button:enabled")  # grisés une fois la réponse donnée
    offered = options.all_inner_texts()
    if not offered:
        return
    for model in fallbacks:
        option = options.filter(has_text=re.compile(rf"{re.escape(model)}(\s+instead)?\s*(prompt_suggestion)?\s*$"))  # « Switch to X » ou « Use X instead », puis le texte de l'icône
        if option.count():
            link.event("Flow", f"Quota insuffisant, passage à {model}", level="warning")
            option.first.dispatch_event("click")
            options.first.wait_for(state="hidden")
            return
    choices = ", ".join(text.split("\n")[0] for text in offered)
    raise RuntimeError(f"Flow attend une réponse et aucun modèle de repli n'est proposé ({choices}), voir {page.url}")


def _model(page: Page, tile: Locator) -> str | None:
    """Le modèle écrit sur la fiche de l'image, qui s'ouvre au survol de son titre."""
    title = tile.locator("flow-tile-hover-footer button").first
    names = "|".join(map(re.escape, config.IMAGE_MODELS))
    row = page.locator(f"{OVERLAY} .metadata-row", has_text=re.compile(rf"({names})\s*$")).first
    try:
        title.dispatch_event("mouseenter", timeout=5000)
        found = re.search(rf"({names})\s*$", row.inner_text(timeout=5000))
        title.dispatch_event("mouseleave", timeout=5000)
        row.wait_for(state="hidden", timeout=5000)  # sinon la suivante lirait cette fiche-ci
    except Error as error:  # l'image est bonne quand même
        print(f"[FLOW] Modèle de l'image illisible : {str(error).splitlines()[0]}")
        return None
    return found and found[1]


def _closest(text: str, prompts: list[str]) -> int:
    """Le prompt le plus proche, mot à mot : l'agent peut changer une ponctuation en le recopiant."""
    words = text.split()
    return max(range(len(prompts)), key=lambda n: SequenceMatcher(None, words, prompts[n].split(), autojunk=False).ratio())


def _download(page: Page, src: str) -> Image.Image:
    response = page.request.get(src.rsplit("=", 1)[0] + "=s0")  # =s0 : pleine résolution
    if not response.ok:
        raise RuntimeError(f"Téléchargement refusé par Flow (HTTP {response.status}).")
    return Image.open(io.BytesIO(response.body())).convert("RGB")
