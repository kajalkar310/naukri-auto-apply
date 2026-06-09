"""Naukri.com browser automation via Playwright.

NOTE ON SELECTORS: Naukri changes its markup frequently and runs bot detection.
Every selector below has fallbacks, and all scraping is defensive (missing
fields degrade to empty strings rather than crashing). The client runs on YOUR
own logged-in account at a human-like pace. Use responsibly and in line with
Naukri's Terms of Service.
"""
from __future__ import annotations

import random
import re
import time
import urllib.parse
from typing import Iterator

from playwright.sync_api import Page, TimeoutError as PWTimeout, sync_playwright

from .matcher import Job

NAUKRI_HOME = "https://www.naukri.com/"
LOGIN_URL = "https://www.naukri.com/nlogin/login"


def _sleep(rng: list[float]) -> None:
    time.sleep(random.uniform(rng[0], rng[1]))


class NaukriClient:
    def __init__(self, cfg: dict, headless: bool = False):
        self.cfg = cfg
        self.headless = headless
        self._pw = None
        self.browser = None
        self.context = None
        self.page: Page | None = None

    # ── lifecycle ────────────────────────────────────────────────────
    def __enter__(self) -> "NaukriClient":
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=self.headless)
        # A realistic UA + viewport reduces trivial bot flags.
        self.context = self.browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1366, "height": 900},
        )
        self.page = self.context.new_page()
        return self

    def __exit__(self, *exc) -> None:
        try:
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
        finally:
            if self._pw:
                self._pw.stop()

    # ── auth ─────────────────────────────────────────────────────────
    def login(self, email: str, password: str) -> None:
        page = self.page
        assert page is not None
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60_000)
        _sleep(self.cfg["limits"]["delay_between_actions"])

        # Email + password fields (placeholder-based, with id fallbacks).
        email_box = page.locator(
            "input[placeholder*='Email'], input#usernameField, input[type='text']"
        ).first
        pwd_box = page.locator(
            "input[placeholder*='password'], input#passwordField, input[type='password']"
        ).first
        email_box.fill(email, timeout=30_000)
        _sleep(self.cfg["limits"]["delay_between_actions"])
        pwd_box.fill(password, timeout=30_000)
        _sleep(self.cfg["limits"]["delay_between_actions"])

        page.locator("button[type='submit'], button:has-text('Login')").first.click()
        # Wait for either the homepage profile chip or a known logged-in marker.
        try:
            page.wait_for_url("**/mnjuser/**", timeout=45_000)
        except PWTimeout:
            # Some accounts land back on the homepage; verify via the nav avatar.
            page.wait_for_selector(
                ".nI-gNb-drawer__bars, .view-profile-wrapper, img.nI-gNb-icon-img",
                timeout=30_000,
            )

    # ── search ───────────────────────────────────────────────────────
    def _search_url(self, keywords: str, page_num: int) -> str:
        s = self.cfg["search"]
        slug = re.sub(r"[^a-z0-9]+", "-", keywords.lower()).strip("-")
        params = {
            "k": keywords,
            "experience": s["experience_min"],
            "pageNo": page_num,
        }
        if s.get("freshness_days"):
            params["jobAge"] = s["freshness_days"]
        if s.get("locations"):
            params["l"] = ", ".join(s["locations"])
        return f"https://www.naukri.com/{slug}-jobs?" + urllib.parse.urlencode(params)

    def iter_search_results(self, keywords: str) -> Iterator[Job]:
        """Yield Job objects from successive search-result pages."""
        page = self.page
        assert page is not None
        max_pages = self.cfg["limits"]["max_pages"]

        for page_num in range(1, max_pages + 1):
            url = self._search_url(keywords, page_num)
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            _sleep(self.cfg["limits"]["delay_between_actions"])

            cards = page.locator("div.srp-jobtuple-wrapper, article.jobTuple")
            count = cards.count()
            if count == 0:
                break

            for i in range(count):
                card = cards.nth(i)
                yield self._parse_card(card)

    def _text_or_empty(self, locator) -> str:
        try:
            if locator.count() == 0:
                return ""
            return (locator.first.inner_text(timeout=3_000) or "").strip()
        except PWTimeout:
            return ""

    def _parse_card(self, card) -> Job:
        title_link = card.locator("a.title").first
        title = self._text_or_empty(title_link)
        url = ""
        try:
            url = title_link.get_attribute("href", timeout=3_000) or ""
        except PWTimeout:
            url = ""

        job_id = ""
        if url:
            # Naukri job URLs embed an id like .../job-listings-...-<id>
            m = re.search(r"-(\d{6,})\b", url)
            job_id = m.group(1) if m else url

        return Job(
            job_id=job_id or url or title,
            title=title,
            company=self._text_or_empty(card.locator("a.comp-name, a.subTitle")),
            location=self._text_or_empty(card.locator("span.locWdth, li.location")),
            experience_text=self._text_or_empty(card.locator("span.expwdth, li.experience")),
            salary_text=self._text_or_empty(card.locator("span.sal-wrap, span.sal, li.salary")),
            description=self._text_or_empty(card.locator("span.job-desc, div.job-description")),
            url=url,
        )

    # ── apply ────────────────────────────────────────────────────────
    def apply_to_job(self, job: Job) -> tuple[bool, str]:
        """Open a job and click apply. Returns (success, status_message).

        Skips jobs that redirect to an external company site ("Apply on company
        site"), since those require site-specific forms we won't auto-fill.
        """
        page = self.page
        assert page is not None
        if not job.url:
            return False, "no-url"

        page.goto(job.url, wait_until="domcontentloaded", timeout=60_000)
        _sleep(self.cfg["limits"]["delay_between_actions"])

        # External application → skip.
        external = page.locator("button#company-site-button, a:has-text('Apply on company site')")
        if external.count() > 0:
            return False, "external-apply-skipped"

        apply_btn = page.locator(
            "button#apply-button, button:has-text('Apply'), span:has-text('Apply')"
        ).first
        if apply_btn.count() == 0:
            return False, "apply-button-not-found"

        apply_btn.click()
        _sleep(self.cfg["limits"]["delay_between_actions"])

        # Naukri sometimes shows a chatbot questionnaire after applying. We can't
        # reliably answer arbitrary questions, so we detect & report it.
        chatbot = page.locator("div.chatbot_DrawerContentWrapper, div._chatBot")
        if chatbot.count() > 0:
            return False, "needs-questionnaire"

        success = page.locator(
            ":has-text('successfully applied'), :has-text('Application sent'), "
            "span.apply-message"
        )
        if success.count() > 0:
            return True, "applied"
        # If no explicit confirmation, assume the click registered but flag it.
        return True, "applied-unconfirmed"
