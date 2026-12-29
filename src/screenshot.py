"""Optional: retake the README screenshot of the map (needs requirements-dev.txt and Chrome)."""
import sys

from playwright.sync_api import sync_playwright

from src.config import FIGURES

url = sys.argv[1] if len(sys.argv) > 1 else "https://caldaco.github.io/seattle-crash-risk/"
with sync_playwright() as p:
    page = p.chromium.launch(channel="chrome").new_page(viewport={"width": 1280, "height": 800})
    page.goto(url)
    page.wait_for_selector("body[data-ready]")
    page.wait_for_timeout(5000)  # let basemap tiles finish
    page.screenshot(path=FIGURES / "web_map.png")
