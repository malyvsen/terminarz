"""Firefox automation for the dziekanat class-schedule search and PDF export."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Protocol

from .credentials import Credentials

logger = logging.getLogger(__name__)

LOGIN_URL = "https://dziekanat.uafm.edu.pl/login"
SCHEDULE_SEARCH_URL = "https://dziekanat.uafm.edu.pl/schedule/search"

__all__ = [
    "LOGIN_URL",
    "SCHEDULE_SEARCH_URL",
    "Browser",
    "fetch_timetable_pdf",
]


class Browser(Protocol):
    def open_login(self) -> None: ...
    def login(self, username: str, password: str, code: str) -> None: ...
    def open_schedule_search(self) -> None: ...
    def set_date_range(self, start: date, end: date) -> None: ...
    def wait_results_in_range(self, start: date, end: date) -> None: ...
    def download_pdf(self, dest: Path) -> None: ...
    def quit(self) -> None: ...


def _default_code(secret: str) -> str:
    import pyotp

    return pyotp.TOTP(secret).now()


def fetch_timetable_pdf(
    start: date,
    end: date,
    dest: Path | str,
    credentials: Credentials | None = None,
    browser_factory: Callable[[], Browser] | None = None,
    code_generator: Callable[[str], str] | None = None,
) -> Path:
    if credentials is None:
        raise ValueError("Missing credentials; pass Credentials with login data")
    make_browser = browser_factory or FirefoxBrowser
    code_for = code_generator or _default_code
    browser: Browser | None = None
    try:
        browser = make_browser()
        logger.info("Opening dziekanat login")
        browser.open_login()
        code = code_for(credentials.totp_secret)
        logger.info("Logging in as %s", credentials.username)
        browser.login(credentials.username, credentials.password, code)
        logger.info("Opening class-schedule search")
        browser.open_schedule_search()
        logger.info("Setting date range %s to %s", start.isoformat(), end.isoformat())
        browser.set_date_range(start, end)
        browser.wait_results_in_range(start, end)
        target = Path(dest)
        logger.info("Downloading PDF export to %s", target)
        browser.download_pdf(target)
        return target
    finally:
        if browser is not None:
            browser.quit()


class FirefoxBrowser:
    """Selenium Firefox driver for the dziekanat site."""

    def __init__(self) -> None:
        from selenium import webdriver
        from selenium.webdriver.firefox.options import Options

        options = Options()
        options.add_argument("--headless")
        self._driver = webdriver.Firefox(options=options)

    def open_login(self) -> None:
        self._driver.get(LOGIN_URL)

    def login(self, username: str, password: str, code: str) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as conditions
        from selenium.webdriver.support.ui import WebDriverWait

        wait = WebDriverWait(self._driver, 30)
        locator = (By.NAME, "username")
        wait.until(conditions.presence_of_element_located(locator)).send_keys(username)
        self._driver.find_element(By.NAME, "password").send_keys(password)
        self._driver.find_element(By.NAME, "code").send_keys(code)
        self._driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()

    def open_schedule_search(self) -> None:
        self._driver.get(SCHEDULE_SEARCH_URL)

    def _digits(self, day: date) -> str:
        return day.strftime("%d%m%Y")

    def set_date_range(self, start: date, end: date) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as conditions
        from selenium.webdriver.support.ui import WebDriverWait

        wait = WebDriverWait(self._driver, 30)
        start_widget = wait.until(
            conditions.presence_of_element_located((By.NAME, "date_from"))
        )
        end_widget = self._driver.find_element(By.NAME, "date_to")
        start_widget.clear()
        start_widget.send_keys(self._digits(start))
        end_widget.clear()
        end_widget.send_keys(self._digits(end))
        actual_start = "".join(
            char for char in start_widget.get_attribute("value") or "" if char.isdigit()
        )
        actual_end = "".join(
            char for char in end_widget.get_attribute("value") or "" if char.isdigit()
        )
        if actual_start != self._digits(start) or actual_end != self._digits(end):
            raise ValueError("Date widgets did not keep the typed range")

    def wait_results_in_range(self, start: date, end: date) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        def _inside(driver) -> bool:
            cells = driver.find_elements(By.CSS_SELECTOR, ".result-date")
            if not cells:
                return False
            wanted = [cell.text for cell in cells]
            return all(start.isoformat() <= text <= end.isoformat() for text in wanted)

        WebDriverWait(self._driver, 60).until(_inside)

    def download_pdf(self, dest: Path) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        self._driver.find_element(By.CSS_SELECTOR, "a.export-pdf").click()
        WebDriverWait(self._driver, 60).until(lambda driver: Path(dest).exists())

    def quit(self) -> None:
        self._driver.quit()
