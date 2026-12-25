"""Shared operational headers in narrow desktop content and mobile, three roles."""
import importlib.util
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import Page

spec = importlib.util.spec_from_file_location("catalog_header_ui", Path(__file__).with_name("fleet-catalog-reads.browser.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
original_goto = Page.goto

def narrow_content(page, url, **options):
    result = original_goto(page, url, **options)
    view = next((v for v in ui.VIEWS.values() if v["route"] == urlparse(url).path), None)
    if view:
        heading = page.get_by_role("heading", name=view["heading"], exact=True)
        heading.wait_for(state="visible")
        heading.locator("xpath=ancestor::header[1]").evaluate("e => { e.style.maxWidth = '600px'; }")
    return result

if __name__ == "__main__":
    Page.goto = narrow_content
    try:
        ui.main()
    finally:
        Page.goto = original_goto
