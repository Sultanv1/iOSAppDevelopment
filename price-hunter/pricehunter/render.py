"""Optional real-browser fallback (Playwright) for pages that need JavaScript to show a price.
Install once:  pip install playwright && playwright install chromium
Set PH_CHROME=/path/to/chrome to use a specific browser binary."""
import os

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class Renderer:
    def __enter__(self):
        try:                       # optional drop-in with fewer bot tells: pip install patchright
            from patchright.sync_api import sync_playwright
        except ImportError:
            from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        kw = {"headless": True, "args": ["--disable-blink-features=AutomationControlled"]}
        exe = os.environ.get("PH_CHROME")
        if exe:
            self.browser = self._pw.chromium.launch(executable_path=exe, **kw)
        else:
            try:                                   # the user's own Chrome looks least like a bot
                self.browser = self._pw.chromium.launch(channel="chrome", **kw)
            except Exception:
                self.browser = self._pw.chromium.launch(**kw)
        self.ctx = self.browser.new_context(user_agent=UA, locale="en-US")
        return self

    def get(self, url, timeout=25000):
        """Return (status, html) after JavaScript has run."""
        page = self.ctx.new_page()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            return (resp.status if resp else 0), page.content()
        finally:
            page.close()

    def __exit__(self, *a):
        try:
            self.browser.close()
        finally:
            self._pw.stop()
