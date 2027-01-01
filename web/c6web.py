"""Shared helpers for driving the Archer C6 'su' web UI with Playwright."""
from playwright.sync_api import Page


def login(page: Page, base: str, password: str):
    """Log in as the web UI user (username is fixed to 'admin')."""
    page.goto(base + "/webpages/login.html", wait_until="networkidle")
    # the widget stores the real value in a hidden input; type into the masked one
    inp = page.locator("#form-login div.password-container input.password-hidden").first
    inp.focus()
    page.keyboard.type(password)
    page.click("#login-btn")
    page.wait_for_url("**/index*.html", timeout=20000)
    page.wait_for_timeout(2500)


def open_backup_page(page: Page):
    """Navigate Advanced -> System Tools -> Backup & Restore; return that frame."""
    page.get_by_text("Advanced", exact=True).first.click()
    page.wait_for_timeout(2000)
    page.get_by_text("System Tools", exact=True).first.click()
    page.wait_for_timeout(1200)
    page.get_by_text("Backup & Restore", exact=True).first.click()
    page.wait_for_timeout(3000)
    for f in page.frames:
        if f.locator("#backup").count() > 0 and f.locator("#restore").count() > 0:
            return f
    raise RuntimeError("Backup & Restore page not found")
