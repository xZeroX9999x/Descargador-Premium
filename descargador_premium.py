"""
Descargador Premium - Extractor de enlaces directos y descargador con progreso.

Usa Selenium para navegar sitios de hosting (uploaded.net, katfile, etc.),
extraer enlaces directos saltando temporizadores/anuncios, y descargar
archivos con barra de progreso y reintentos automáticos.

Dependencias:
    pip install selenium webdriver-manager requests tqdm

Uso:
    python descargador_premium.py <url> [--output archivo.ext] [--headless]
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None  # Fallback sin barra de progreso

# ─── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("descargador")

# ─── Constantes ─────────────────────────────────────────────────────────────
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

# Selectores CSS por hosting — fácil de extender
SITE_SELECTORS: dict[str, list[str]] = {
    "uploaded.net": [
        "a#download-btn",
        "a.btn-primary[href*='http']",
        "form#download-form button[type='submit']",
    ],
    "katfile.com": [
        "button#downloadbtn",
        "a.download-link",
        "span.download_link a[href*='http']",
    ],
    "_default": [
        "a.btn-download",
        "a.get-link",
        "a.download-btn",
        "a[href*='download']",
        "button.download",
        "a.btn-primary[href*='http']",
    ],
}

POPUP_CLOSE_SELECTORS = [
    "div.close-btn",
    "span.x-icon",
    "button.close",
    "a.close-popup",
    "[class*='close'][class*='btn']",
    "[id*='close']",
]

CHUNK_SIZE = 1024 * 64  # 64 KB — mejor throughput que 8 KB
MAX_POPUP_RETRIES = 2
MAX_DOWNLOAD_RETRIES = 3
DOWNLOAD_TIMEOUT = 30  # segundos para connect


# ─── Clase principal ────────────────────────────────────────────────────────
class PremiumDownloader:
    """Extrae enlaces directos de hostings y descarga archivos con progreso."""

    def __init__(
        self,
        *,
        headless: bool = True,
        download_dir: Optional[str] = None,
        chrome_binary: Optional[str] = None,
    ):
        self.headless = headless
        self.chrome_binary = chrome_binary
        self.download_dir = Path(download_dir) if download_dir else Path.cwd()
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self._driver: Optional[webdriver.Chrome] = None
        self._tmp_profile: Optional[str] = None

    # ── Context manager para limpieza automática ────────────────────────────
    def __enter__(self) -> "PremiumDownloader":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ── Driver lazy-init (no se crea hasta que se necesita) ─────────────────
    @property
    def driver(self) -> webdriver.Chrome:
        if self._driver is None:
            self._driver = self._create_driver()
        return self._driver

    def _create_driver(self) -> webdriver.Chrome:
        """
        Crea el driver probando varias configuraciones progresivamente.
        Si una falla, intenta la siguiente con flags distintos.
        """
        # Limpiar cualquier perfil temporal anterior
        self._cleanup_tmp_profile()

        # Perfil temporal único — evita conflictos con Chrome ya abierto
        import tempfile
        self._tmp_profile = tempfile.mkdtemp(prefix="selenium_chrome_")
        log.debug("Perfil temporal: %s", self._tmp_profile)

        # Localizar Chrome
        chrome_binary = self.chrome_binary or self._find_chrome_binary()
        if not chrome_binary:
            raise RuntimeError(
                "Chrome no encontrado. Instálalo desde https://www.google.com/chrome/ "
                "o especifica la ruta con --chrome-path"
            )
        log.debug("Chrome binary: %s", chrome_binary)

        # Configuraciones a probar de más a menos compatible
        configs = [
            {"name": "headless moderno",   "headless_flag": "--headless=new", "stealth": False},
            {"name": "headless clásico",   "headless_flag": "--headless",     "stealth": False},
            {"name": "con stealth flags",  "headless_flag": "--headless=new", "stealth": True},
        ]

        last_error: Optional[Exception] = None
        for i, cfg in enumerate(configs, 1):
            try:
                opts = self._build_options(chrome_binary, cfg)
                log.debug("Intento %d/%d: %s", i, len(configs), cfg["name"])
                driver = webdriver.Chrome(options=opts)

                # Anti-detección aplicada después del init (más confiable)
                try:
                    driver.execute_cdp_cmd(
                        "Page.addScriptToEvaluateOnNewDocument",
                        {"source": "Object.defineProperty(navigator, 'webdriver', "
                                   "{get: () => undefined})"},
                    )
                except WebDriverException:
                    pass  # No crítico

                driver.set_page_load_timeout(60)
                log.debug("Chrome iniciado correctamente (%s)", cfg["name"])
                return driver

            except WebDriverException as exc:
                last_error = exc
                msg = (exc.msg or str(exc))[:150]
                log.warning("Intento %d (%s) falló: %s", i, cfg["name"], msg)
                # Limpiar perfil entre intentos por si quedó corrupto
                self._cleanup_tmp_profile()
                self._tmp_profile = tempfile.mkdtemp(prefix="selenium_chrome_")

        raise RuntimeError(
            f"No se pudo iniciar Chrome tras {len(configs)} intentos.\n"
            f"Último error: {last_error}\n\n"
            f"Posibles soluciones:\n"
            f"  1. Cierra TODAS las ventanas de Chrome y reintenta\n"
            f"  2. Actualiza Chrome a la última versión\n"
            f"  3. Ejecuta con --no-headless para ver qué pasa visualmente\n"
            f"  4. Verifica que no haya antivirus bloqueando chromedriver.exe\n"
        ) from last_error

    def _build_options(self, chrome_binary: str, cfg: dict) -> Options:
        """Construye las opciones de Chrome para una configuración dada."""
        opts = Options()
        opts.binary_location = chrome_binary

        if self.headless:
            opts.add_argument(cfg["headless_flag"])

        # Flags de estabilidad (esenciales en Windows)
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-extensions")
        opts.add_argument("--disable-software-rasterizer")
        opts.add_argument("--disable-background-networking")
        opts.add_argument("--disable-default-apps")
        opts.add_argument("--no-first-run")
        opts.add_argument("--no-default-browser-check")

        # Perfil temporal — CLAVE para evitar "Chrome instance exited"
        opts.add_argument(f"--user-data-dir={self._tmp_profile}")

        opts.add_argument(f"--user-agent={USER_AGENT}")

        # Flags stealth solo en config 3 (pueden crashear Chrome moderno)
        if cfg["stealth"]:
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])
            opts.add_experimental_option("useAutomationExtension", False)

        return opts

    def _cleanup_tmp_profile(self) -> None:
        """Borra el directorio del perfil temporal."""
        profile = getattr(self, "_tmp_profile", None)
        if profile and os.path.isdir(profile):
            import shutil
            shutil.rmtree(profile, ignore_errors=True)
        self._tmp_profile = None

    @staticmethod
    def _find_chrome_binary() -> Optional[str]:
        """Busca el ejecutable de Chrome/Chromium/Edge en rutas comunes."""
        import platform
        import shutil

        system = platform.system()
        candidates: list[str] = []

        if system == "Windows":
            local_app = os.environ.get("LOCALAPPDATA", "")
            program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
            program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
            candidates = [
                rf"{program_files}\Google\Chrome\Application\chrome.exe",
                rf"{program_files_x86}\Google\Chrome\Application\chrome.exe",
                rf"{local_app}\Google\Chrome\Application\chrome.exe",
                rf"{program_files}\Chromium\Application\chrome.exe",
                rf"{program_files}\Microsoft\Edge\Application\msedge.exe",
                rf"{program_files_x86}\Microsoft\Edge\Application\msedge.exe",
                rf"{program_files}\BraveSoftware\Brave-Browser\Application\brave.exe",
            ]
        elif system == "Darwin":  # macOS
            candidates = [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            ]
        else:  # Linux
            for name in ("google-chrome", "google-chrome-stable", "chromium",
                        "chromium-browser", "microsoft-edge", "brave-browser"):
                path = shutil.which(name)
                if path:
                    candidates.append(path)
            candidates.extend([
                "/usr/bin/google-chrome",
                "/usr/bin/chromium",
                "/snap/bin/chromium",
            ])

        for path in candidates:
            if path and os.path.isfile(path):
                return path
        return None

    # ── Detectar qué hosting es ─────────────────────────────────────────────
    @staticmethod
    def _get_site_key(url: str) -> str:
        hostname = urlparse(url).hostname or ""
        for key in SITE_SELECTORS:
            if key != "_default" and key in hostname:
                return key
        return "_default"

    # ── Cerrar popups/overlays molestos ─────────────────────────────────────
    def _dismiss_popups(self) -> None:
        for selector in POPUP_CLOSE_SELECTORS:
            try:
                btn = self.driver.find_element(By.CSS_SELECTOR, selector)
                if btn.is_displayed():
                    btn.click()
                    log.debug("Popup cerrado con selector: %s", selector)
                    time.sleep(0.5)
            except NoSuchElementException:
                continue
            except Exception as exc:
                log.debug("Error cerrando popup (%s): %s", selector, exc)

    # ── Extraer enlace directo ──────────────────────────────────────────────
    def get_direct_link(self, url: str) -> Optional[str]:
        """
        Navega a *url*, cierra popups, busca el botón de descarga,
        y devuelve el enlace directo o None si falla.
        """
        log.info("Navegando a: %s", url)
        site_key = self._get_site_key(url)
        selectors = SITE_SELECTORS[site_key]

        self.driver.get(url)

        # Esperar a que el DOM esté listo
        WebDriverWait(self.driver, 15).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        # Intentar cerrar popups iniciales
        self._dismiss_popups()

        # ── Fase 1: Buscar y clickar botón de descarga ──────────────────────
        direct_link = self._try_click_download(selectors)
        if direct_link:
            return direct_link

        # ── Fase 2: Reintentar tras cerrar popups (con límite) ──────────────
        for attempt in range(1, MAX_POPUP_RETRIES + 1):
            log.info("Reintento %d/%d — cerrando popups...", attempt, MAX_POPUP_RETRIES)
            self._dismiss_popups()
            time.sleep(2)
            direct_link = self._try_click_download(selectors)
            if direct_link:
                return direct_link

        # ── Fase 3: Búsqueda genérica en el DOM ────────────────────────────
        log.info("Búsqueda genérica de enlaces en el DOM...")
        direct_link = self._extract_link_from_dom(url)
        if direct_link:
            return direct_link

        log.warning("No se pudo extraer un enlace directo de: %s", url)
        return None

    def _try_click_download(self, selectors: list[str]) -> Optional[str]:
        """Intenta clickar cada selector y extraer el href resultante."""
        for selector in selectors:
            try:
                btn = WebDriverWait(self.driver, 8).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                )
                href = btn.get_attribute("href")

                # Si el botón ya tiene un href directo válido, usarlo
                if href and self._is_valid_download_link(href):
                    log.info("Enlace directo encontrado en atributo href")
                    return href

                # Si no, clickar y esperar redirección / nuevo enlace
                btn.click()
                log.debug("Click en selector: %s", selector)

                # Esperar posible temporizador del hosting
                time.sleep(6)
                self._dismiss_popups()

                # Revisar si la URL cambió a un enlace de descarga
                current = self.driver.current_url
                if current != self.driver.current_url and self._is_valid_download_link(current):
                    return current

                # Buscar nuevo enlace en el DOM post-click
                link = self._extract_link_from_dom(current)
                if link:
                    return link

            except TimeoutException:
                log.debug("Timeout esperando selector: %s", selector)
            except Exception as exc:
                log.debug("Error con selector %s: %s", selector, exc)

        return None

    def _extract_link_from_dom(self, original_url: str) -> Optional[str]:
        """Busca enlaces candidatos a descarga directa en el DOM actual."""
        original_host = urlparse(original_url).hostname or ""

        try:
            anchors = self.driver.find_elements(By.TAG_NAME, "a")
            candidates: list[str] = []

            for a in anchors:
                href = a.get_attribute("href")
                if href and self._is_valid_download_link(href):
                    candidates.append(href)

            if not candidates:
                return None

            # Priorizar enlaces del mismo dominio
            same_domain = [c for c in candidates if original_host in c]
            if same_domain:
                return same_domain[0]

            return candidates[0]

        except Exception as exc:
            log.debug("Error extrayendo del DOM: %s", exc)
            return None

    @staticmethod
    def _is_valid_download_link(url: str) -> bool:
        """Filtra URLs de anuncios, trackers y basura."""
        if not url or not url.startswith("http"):
            return False
        blocked = [
            "doubleclick", "googlesyndication", "googleadservices",
            "facebook.com", "twitter.com", "analytics", "tracker",
            "adsense", "adservice", "popup", "javascript:", "#",
        ]
        url_lower = url.lower()
        return not any(b in url_lower for b in blocked)

    # ── Descarga con progreso y reintentos ──────────────────────────────────
    def download_file(
        self,
        url: str,
        filename: Optional[str] = None,
    ) -> Optional[Path]:
        """
        Descarga *url* con barra de progreso, reintentos y headers correctos.
        Devuelve el Path del archivo descargado o None si falla.
        """
        # Extraer nombre del archivo si no se proporcionó
        if not filename:
            filename = self._guess_filename(url)
        filepath = self.download_dir / filename

        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }

        session = self._build_session()

        for attempt in range(1, MAX_DOWNLOAD_RETRIES + 1):
            try:
                log.info(
                    "Descargando (intento %d/%d): %s",
                    attempt, MAX_DOWNLOAD_RETRIES, filename,
                )
                response = session.get(
                    url,
                    headers=headers,
                    stream=True,
                    timeout=(DOWNLOAD_TIMEOUT, None),  # (connect, read)
                )
                response.raise_for_status()

                total = int(response.headers.get("content-length", 0))
                self._write_stream(response, filepath, total)

                log.info("Descarga completada: %s (%s)", filepath, self._fmt_size(total))
                return filepath

            except requests.RequestException as exc:
                log.warning("Error de descarga (intento %d): %s", attempt, exc)
                if attempt < MAX_DOWNLOAD_RETRIES:
                    wait = 2 ** attempt
                    log.info("Reintentando en %ds...", wait)
                    time.sleep(wait)

        log.error("Descarga fallida tras %d intentos: %s", MAX_DOWNLOAD_RETRIES, url)
        return None

    @staticmethod
    def _build_session() -> requests.Session:
        """Session con retry automático para errores de red transitorios."""
        session = requests.Session()
        retries = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    @staticmethod
    def _write_stream(response: requests.Response, filepath: Path, total: int) -> None:
        """Escribe el stream a disco con barra de progreso."""
        if tqdm and total > 0:
            with (
                open(filepath, "wb") as f,
                tqdm(total=total, unit="B", unit_scale=True, desc=filepath.name) as bar,
            ):
                for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                    f.write(chunk)
                    bar.update(len(chunk))
        else:
            downloaded = 0
            with open(filepath, "wb") as f:
                for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = downloaded / total * 100
                        print(f"\r  Progreso: {pct:.1f}%", end="", flush=True)
            if total > 0:
                print()  # Nueva línea tras el progreso

    @staticmethod
    def _guess_filename(url: str) -> str:
        """Extrae un nombre de archivo razonable de la URL."""
        path = urlparse(url).path
        name = unquote(os.path.basename(path))
        # Limpiar caracteres inválidos
        name = re.sub(r'[<>:"/\\|?*]', "_", name)
        return name if name and name != "/" else "descarga"

    @staticmethod
    def _fmt_size(size_bytes: int) -> str:
        for unit in ("B", "KB", "MB", "GB"):
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"

    # ── Limpieza ────────────────────────────────────────────────────────────
    def close(self) -> None:
        if self._driver:
            try:
                self._driver.quit()
            except WebDriverException:
                pass
            finally:
                self._driver = None
            log.debug("Driver cerrado")
        self._cleanup_tmp_profile()


# ─── CLI ────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Descargador Premium — extrae enlaces directos de hostings",
    )
    parser.add_argument("url", help="URL del archivo en el hosting")
    parser.add_argument(
        "-o", "--output",
        help="Nombre del archivo de salida (auto-detectado si se omite)",
    )
    parser.add_argument(
        "-d", "--dir",
        default=".",
        help="Directorio de descarga (default: directorio actual)",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Mostrar ventana del navegador (útil para debug)",
    )
    parser.add_argument(
        "--chrome-path",
        default=os.environ.get("CHROME_BINARY"),
        help="Ruta al ejecutable de Chrome (auto-detectado si se omite). "
             "También se puede definir vía la variable CHROME_BINARY.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Activar logs de depuración",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.verbose:
        log.setLevel(logging.DEBUG)

    with PremiumDownloader(
        headless=not args.no_headless,
        download_dir=args.dir,
        chrome_binary=args.chrome_path,
    ) as dl:
        # 1. Extraer enlace directo
        direct_link = dl.get_direct_link(args.url)

        if not direct_link:
            log.error("No se pudo obtener enlace directo. Abortando.")
            sys.exit(1)

        log.info("Enlace directo: %s", direct_link)

        # 2. Descargar archivo
        result = dl.download_file(direct_link, filename=args.output)

        if result:
            log.info("Archivo guardado en: %s", result.resolve())
        else:
            sys.exit(1)


if __name__ == "__main__":
    main()
