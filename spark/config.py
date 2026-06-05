"""Environment-driven configuration with runtime capability detection.

The whole point of this module: nothing else in the codebase should ever read
``os.environ`` directly or branch on "is library X installed". They ask
``settings`` and ``capabilities`` instead. That keeps graceful-degradation logic
in exactly one place.
"""
from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass, field
from pathlib import Path

# Load .env if python-dotenv is available (it's a core dependency, but be defensive).
try:  # pragma: no cover - trivial
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent / "web"

# Vercel (and other serverless runtimes) only allow writes to /tmp.
# Detect by the VERCEL env var that Vercel injects automatically.
_ON_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
if _ON_SERVERLESS:
    DATA_DIR = Path("/tmp/spark_data")
    UPLOAD_DIR = Path("/tmp/spark_data/uploads")
else:
    DATA_DIR = BASE_DIR / "data"
    UPLOAD_DIR = DATA_DIR / "uploads"

for _d in (DATA_DIR, UPLOAD_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def _env_bool(key: str, default: bool = False) -> bool:
    raw = os.environ.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class Settings:
    # --- server ---
    host: str = field(default_factory=lambda: _env("SPARK_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(_env("SPARK_PORT", "8000") or 8000))
    env: str = field(default_factory=lambda: _env("SPARK_ENV", "development"))
    currency: str = field(default_factory=lambda: _env("SPARK_CURRENCY", "INR"))
    timezone: str = field(default_factory=lambda: _env("SPARK_TIMEZONE", "Asia/Kolkata"))

    # --- LLM ---
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4o"))
    openai_mini_model: str = field(
        default_factory=lambda: _env("OPENAI_MINI_MODEL", "gpt-4o-mini")
    )

    # --- news ---
    newsapi_key: str = field(default_factory=lambda: _env("NEWSAPI_KEY"))
    gdelt_enabled: bool = field(default_factory=lambda: _env_bool("GDELT_ENABLED", True))

    # --- markets ---
    finnhub_key: str = field(default_factory=lambda: _env("FINNHUB_KEY"))
    alphavantage_key: str = field(default_factory=lambda: _env("ALPHAVANTAGE_KEY"))

    # --- watchlist ---
    producthunt_token: str = field(default_factory=lambda: _env("PRODUCTHUNT_TOKEN"))
    crunchbase_key: str = field(default_factory=lambda: _env("CRUNCHBASE_KEY"))

    # --- health ---
    usda_fdc_key: str = field(default_factory=lambda: _env("USDA_FDC_KEY"))

    # --- OCR ---
    ocr_provider: str = field(default_factory=lambda: _env("OCR_PROVIDER", "auto"))
    azure_docintel_endpoint: str = field(
        default_factory=lambda: _env("AZURE_DOCINTEL_ENDPOINT")
    )
    azure_docintel_key: str = field(default_factory=lambda: _env("AZURE_DOCINTEL_KEY"))

    # --- paths ---
    db_path: Path = field(default_factory=lambda: DATA_DIR / "spark.db")

    # ---- convenience flags ----
    @property
    def llm_enabled(self) -> bool:
        return bool(self.openai_api_key) and _module_available("openai")

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def currency_symbol(self) -> str:
        return {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(
            self.currency.upper(), self.currency.upper() + " "
        )


@dataclass(frozen=True)
class Capabilities:
    """A snapshot of which integrations are live vs. running on sample data.

    Surfaced verbatim in the dashboard banner so the user always knows what is
    real. This is honesty-as-a-feature.
    """

    llm: bool
    newsapi: bool
    gdelt: bool
    markets: bool
    producthunt: bool
    crunchbase: bool
    usda: bool
    ocr: bool

    def as_dict(self) -> dict:
        return {
            "llm": self.llm,
            "newsapi": self.newsapi,
            "gdelt": self.gdelt,
            "markets": self.markets,
            "producthunt": self.producthunt,
            "crunchbase": self.crunchbase,
            "usda": self.usda,
            "ocr": self.ocr,
        }

    @property
    def live_count(self) -> int:
        return sum(1 for v in self.as_dict().values() if v)


settings = Settings()


def detect_capabilities(s: Settings = settings) -> Capabilities:
    ocr_live = bool(
        s.llm_enabled
        or (s.azure_docintel_endpoint and s.azure_docintel_key)
    )
    return Capabilities(
        llm=s.llm_enabled,
        newsapi=bool(s.newsapi_key),
        gdelt=s.gdelt_enabled,
        markets=bool(s.finnhub_key or s.alphavantage_key),
        producthunt=bool(s.producthunt_token),
        crunchbase=bool(s.crunchbase_key),
        usda=bool(s.usda_fdc_key),
        ocr=ocr_live,
    )


capabilities = detect_capabilities()
