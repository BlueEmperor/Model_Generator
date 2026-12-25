"""Un seul Chrome par processus de tests : le lancer pour chacun coûterait plus que bien des tests."""

from functools import cache

from playwright.sync_api import Browser, sync_playwright


@cache
def chrome() -> Browser:
    return sync_playwright().start().chromium.launch(channel="chrome", args=["--enable-unsafe-swiftshader"])
