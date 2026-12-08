"""Firefox automation for the dziekanat student plan and iCal export."""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from .credentials import Credentials
from .download import download_export

logger = logging.getLogger(__name__)

LOGIN_URL = "https://dziekanat.uafm.edu.pl/LogowanieOidc"
SCHEDULE_SEARCH_URL = "https://dziekanat.uafm.edu.pl/Plany/PlanyStudentow"
EXPORT_URL = "https://dziekanat.uafm.edu.pl/Plany/WydrukStudentaical"

__all__ = [
    "EXPORT_URL",
    "LOGIN_URL",
    "SCHEDULE_SEARCH_URL",
    "Browser",
    "choose_otp_device",
    "fetch_timetable_ical",
]


class Browser(Protocol):
    def open_login(self) -> None: ...
    def login(
        self,
        username: str,
        password: str,
        code_factory: Callable[[], str],
        otp_device: str | None = None,
    ) -> None: ...
    def open_schedule_search(self) -> None: ...
    def set_date_range(self, start: date, end: date) -> None: ...
    def wait_results_in_range(self, start: date, end: date) -> None: ...
    def session_cookies(self) -> list[dict]: ...
    def quit(self) -> None: ...


def _default_code(secret: str) -> str:
    import pyotp

    return pyotp.TOTP(secret).now()


def choose_otp_device(devices: list[tuple[str, str]], otp_device: str | None) -> str:
    """Pick the Keycloak OTP credential id from (id, label) pairs."""

    if not devices:
        raise ValueError("Keycloak showed no OTP credentials to choose from")
    if len(devices) == 1:
        return devices[0][0]
    if otp_device is None:
        labels = ", ".join(label for _, label in devices)
        raise ValueError(
            f"Multiple OTP devices configured; set otp_device to one of: {labels}"
        )
    for device_id, label in devices:
        if label == otp_device:
            return device_id
    labels = ", ".join(label for _, label in devices)
    raise ValueError(f"Unknown otp_device {otp_device!r}; available: {labels}")


def fetch_timetable_ical(
    start: date,
    end: date,
    dest: Path | str,
    credentials: Credentials,
    browser_factory: Callable[[], Browser] | None = None,
    code_generator: Callable[[str], str] | None = None,
) -> Path:
    make_browser = browser_factory or FirefoxBrowser
    code_for = code_generator or _default_code
    browser: Browser | None = None
    try:
        browser = make_browser()
        logger.info("Opening dziekanat login")
        browser.open_login()
        logger.info("Logging in as %s", credentials.username)
        browser.login(
            credentials.username,
            credentials.password,
            lambda: code_for(credentials.totp_secret),
            credentials.otp_device,
        )
        logger.info("Opening student plan")
        browser.open_schedule_search()
        logger.info("Setting date range %s to %s", start.isoformat(), end.isoformat())
        browser.set_date_range(start, end)
        browser.wait_results_in_range(start, end)
        logger.info("Downloading iCal export")
        return download_export(browser.session_cookies(), EXPORT_URL, dest)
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

    def _wait(self, timeout: int = 30):
        from selenium.webdriver.support.ui import WebDriverWait

        return WebDriverWait(self._driver, timeout)

    def _keycloak_error(self) -> str | None:
        from selenium.webdriver.common.by import By

        for selector in (".kc-feedback-text", ".alert-error"):
            try:
                elements = self._driver.find_elements(By.CSS_SELECTOR, selector)
            except Exception:
                continue
            texts = [
                element.text.strip() for element in elements if element.text.strip()
            ]
            if texts:
                return " | ".join(texts)
        return None

    def open_login(self) -> None:
        self._driver.get(LOGIN_URL)

    def login(
        self,
        username: str,
        password: str,
        code_factory: Callable[[], str],
        otp_device: str | None = None,
    ) -> None:
        self._submit_credentials(username, password)
        self._select_otp_device(otp_device)
        self._submit_otp(code_factory())
        self._await_app()

    def _submit_credentials(self, username: str, password: str) -> None:
        from selenium.common.exceptions import NoSuchElementException, TimeoutException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as conditions

        try:
            self._wait(60).until(
                conditions.presence_of_element_located((By.CSS_SELECTOR, "#username"))
            ).send_keys(username)
            self._driver.find_element(By.CSS_SELECTOR, "#password").send_keys(password)
            self._driver.find_element(By.CSS_SELECTOR, "#kc-login").click()
        except (NoSuchElementException, TimeoutException) as exc:
            raise RuntimeError(
                "Keycloak credentials step failed: "
                f"{self._keycloak_error() or 'login form never appeared'}"
            ) from exc

    def _otp_devices(self) -> list[tuple[str, str]]:
        from selenium.webdriver.common.by import By

        pairs: list[tuple[str, str]] = []
        for radio in self._driver.find_elements(By.CSS_SELECTOR, 'input[type="radio"]'):
            value = (
                radio.get_attribute("value") or radio.get_attribute("id") or ""
            ).strip()
            label = ""
            radio_id = radio.get_attribute("id")
            if radio_id:
                matches = self._driver.find_elements(
                    By.CSS_SELECTOR, f'label[for="{radio_id}"]'
                )
                if matches:
                    label = matches[0].text.strip()
            if not label:
                label = (value or "").strip()
            if value or label:
                pairs.append((value or label, label or value))
        if pairs:
            return pairs
        for option in self._driver.find_elements(By.CSS_SELECTOR, "select option"):
            value = (option.get_attribute("value") or "").strip()
            label = option.text.strip()
            if value or label:
                pairs.append((value or label, label or value))
        return pairs

    def _click_device(self, device_id: str) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import Select

        for radio in self._driver.find_elements(By.CSS_SELECTOR, 'input[type="radio"]'):
            value = (
                radio.get_attribute("value") or radio.get_attribute("id") or ""
            ).strip()
            if value == device_id:
                radio.click()
                return
        for select in self._driver.find_elements(By.CSS_SELECTOR, "select"):
            options = select.find_elements(By.CSS_SELECTOR, "option")
            if any(
                ((option.get_attribute("value") or "").strip() == device_id)
                or (option.text.strip() == device_id)
                for option in options
            ):
                Select(select).select_by_value(device_id)
                return
        raise RuntimeError(f"OTP device {device_id!r} disappeared from the page")

    def _select_otp_device(self, otp_device: str | None) -> None:
        from selenium.common.exceptions import TimeoutException

        try:
            self._wait().until(lambda _: self._otp_devices())
        except TimeoutException as exc:
            raise RuntimeError(
                "Keycloak OTP choice never appeared: "
                f"{self._keycloak_error() or 'no devices found'}"
            ) from exc
        self._click_device(choose_otp_device(self._otp_devices(), otp_device))

    def _submit_otp(self, code: str) -> None:
        from selenium.common.exceptions import NoSuchElementException, TimeoutException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as conditions

        try:
            self._wait().until(
                conditions.presence_of_element_located((By.CSS_SELECTOR, "#otp"))
            ).send_keys(code)
            try:
                self._driver.find_element(By.CSS_SELECTOR, "#kc-login").click()
            except NoSuchElementException:
                self._driver.find_element(
                    By.CSS_SELECTOR, 'input[type="submit"]'
                ).click()
        except (NoSuchElementException, TimeoutException) as exc:
            raise RuntimeError(
                "Keycloak OTP step failed: "
                f"{self._keycloak_error() or 'OTP form never appeared'}"
            ) from exc

    def _await_app(self) -> None:
        from selenium.common.exceptions import TimeoutException

        try:
            self._wait(60).until(
                lambda driver: (
                    urlparse(driver.current_url).hostname == "dziekanat.uafm.edu.pl"
                )
            )
        except TimeoutException as exc:
            raise RuntimeError(
                "Keycloak did not return to dziekanat: "
                f"{self._keycloak_error() or self._driver.current_url}"
            ) from exc

    def open_schedule_search(self) -> None:
        self._driver.get(SCHEDULE_SEARCH_URL)

    def set_date_range(self, start: date, end: date) -> None:
        for name, day in (("DataOd", start), ("DataDo", end)):
            read_back = self._driver.execute_script(
                "var control = ASPxClientControl.GetControlCollection()"
                ".GetByName(arguments[0]);"
                "control.SetDate(new Date(arguments[1], arguments[2], arguments[3]));"
                "var set = control.GetDate();"
                "return [set.getFullYear(), set.getMonth(), set.getDate()];",
                name,
                day.year,
                day.month - 1,
                day.day,
            )
            if list(read_back) != [day.year, day.month - 1, day.day]:
                raise ValueError(
                    f"Date editor {name} did not keep {day.isoformat()}: {read_back!r}"
                )
        self._driver.execute_script("FiltrujDane(gridViewPlanyStudentow);")

    def wait_results_in_range(self, start: date, end: date) -> None:
        from selenium.common.exceptions import TimeoutException

        del start, end
        try:
            self._wait(5).until(
                lambda driver: driver.execute_script(
                    "return (typeof gridViewPlanyStudentow !== 'undefined')"
                    " && gridViewPlanyStudentow.InCallback();"
                )
            )
        except TimeoutException:
            pass
        try:
            self._wait(60).until(
                lambda driver: driver.execute_script(
                    "if (typeof gridViewPlanyStudentow === 'undefined'"
                    " || gridViewPlanyStudentow.InCallback()) return false;"
                    "var text = document.body ? document.body.innerText : '';"
                    "return text.indexOf('Data Zajęć:') !== -1"
                    " || text.indexOf('Brak danych do wyświetlania') !== -1;"
                )
            )
        except TimeoutException as exc:
            raise RuntimeError(
                "Student plan results never settled for the requested range"
            ) from exc

    def session_cookies(self) -> list[dict]:
        return self._driver.get_cookies()

    def quit(self) -> None:
        self._driver.quit()
