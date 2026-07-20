"""Visible Playwright driver for a WorkBuddy-created OAuth login URL."""

from __future__ import annotations

from threading import Event
from urllib.parse import parse_qs, urlparse


def validate_oauth_url(url: str) -> str:
    parsed = urlparse(url.strip())
    query = parse_qs(parsed.query)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "www.codebuddy.cn"
        or parsed.path != "/login/"
        or query.get("platform") != ["workbuddy"]
        or not query.get("state", [""])[0]
    ):
        raise ValueError("需要 WorkBuddy 客户端生成的 CodeBuddy OAuth 链接")
    return url.strip()


class ConfirmationGate:
    """A GUI-owned gate that prevents background code from clicking final login."""

    def __init__(self) -> None:
        self._event = Event()

    def confirm(self) -> None:
        self._event.set()

    def wait(self) -> None:
        self._event.wait()


class PlaywrightOAuthDriver:
    """Keeps the OAuth page visible and pauses before the final login click."""

    def __init__(self, oauth_url: str, confirmation_gate: ConfirmationGate | None = None):
        self.oauth_url = validate_oauth_url(oauth_url)
        self.confirmation_gate = confirmation_gate or ConfirmationGate()
        self.playwright = None
        self.browser = None
        self.page = None

    def open(self) -> None:
        from playwright.sync_api import sync_playwright

        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=False)
        self.page = self.browser.new_page()
        self.reset()

    def reset(self) -> None:
        self.page.goto(self.oauth_url, wait_until="domcontentloaded")
        self.page.get_by_role("checkbox").check(force=True)
        self.page.get_by_text("手机号", exact=True).click()

    def request_sms(self, phone: str) -> None:
        frame = self.page.frame_locator("iframe")
        frame.get_by_placeholder("请输入你的手机号", exact=True).fill(phone)
        frame.get_by_role("button", name="获取验证码", exact=True).click()

    def submit_sms(self, code: str) -> None:
        frame = self.page.frame_locator("iframe")
        frame.get_by_placeholder("请输入验证码", exact=True).fill(code)

    def confirm_final_step(self) -> None:
        frame = self.page.frame_locator("iframe")
        frame.get_by_role("button", name="登录", exact=True).click()

    def close(self) -> None:
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()

    def save_screenshot(self, path: str) -> None:
        if self.page:
            try:
                self.page.screenshot(path=path)
            except Exception:
                pass
