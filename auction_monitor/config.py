from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(slots=True)
class TargetAddress:
    city: str = "Москва"
    street: str = ""
    house: str = ""
    building: str | None = None
    structure: str | None = None
    flat: str | None = None
    rooms: list[str] = field(default_factory=list)
    area_min: float | None = None
    area_max: float | None = None
    extra_terms: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TelegramConfig:
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""
    disable_notification: bool = False


@dataclass(slots=True)
class SourceConfig:
    enabled: bool = True
    kind: str = "generic_html"
    urls: list[str] = field(default_factory=list)
    max_pages: int = 2
    max_details: int = 50
    timeout_sec: int = 25
    torgi_cat_codes: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=lambda: ["PUBLISHED", "APPLICATIONS_SUBMISSION"])
    verify_ssl: bool = True
    ca_bundle: str | None = None
    # Шаблоны URL для HTML-площадок, где поиск можно выполнить через GET-параметр.
    # В шаблоне можно использовать {query} — он будет URL-encoded.
    search_url_templates: list[str] = field(default_factory=list)
    source_type: str = ""


@dataclass(slots=True)
class VpsConfig:
    base_url: str = ""
    device_token: str = ""
    request_timeout: float = 20.0
    local_queue_db_path: str = "data/device_queue.sqlite3"
    heartbeat_interval_seconds: int = 43200
    config_refresh_interval_seconds: int = 3600
    batch_size: int = 50
    request_max_attempts: int = 3
    retry_backoff_base_seconds: float = 1.0
    send_max_batches_per_cycle: int = 3


@dataclass(slots=True)
class AppConfig:
    target: TargetAddress
    min_score_notify: int = 45
    db_path: str = "data/auction_monitor.sqlite3"
    check_interval_minutes: int = 180
    user_agent: str = "Mozilla/5.0 auction-monitor/1.0 (+personal use)"
    keywords: list[str] = field(default_factory=lambda: [
        "комната",
        "комнаты",
        "жилое помещение",
        "помещение",
        "квартира",
        "доля",
    ])
    exclude_keywords: list[str] = field(default_factory=lambda: [
        "машино-место",
        "машиноместо",
        "гараж",
        "автомобиль",
        "земельный участок",
        "нежилое помещение",
    ])
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    sources: dict[str, SourceConfig] = field(default_factory=dict)
    search_queries_override: list[str] = field(default_factory=list)
    vps: VpsConfig = field(default_factory=VpsConfig)


def load_env_file(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def _vps_from_env(db_path: str) -> VpsConfig:
    default_queue_path = str(Path(db_path).with_name("device_queue.sqlite3"))
    return VpsConfig(
        base_url=_env_str("VPS_BASE_URL"),
        device_token=_env_str("VPS_DEVICE_TOKEN"),
        request_timeout=_env_float("VPS_REQUEST_TIMEOUT", 20.0),
        local_queue_db_path=_env_str("LOCAL_QUEUE_DB_PATH", default_queue_path) or default_queue_path,
        heartbeat_interval_seconds=_env_int("HEARTBEAT_INTERVAL_SECONDS", 43200),
        config_refresh_interval_seconds=_env_int("CONFIG_REFRESH_INTERVAL_SECONDS", 3600),
        batch_size=_env_int("BATCH_SIZE", 50),
        request_max_attempts=_env_int("VPS_REQUEST_MAX_ATTEMPTS", 3),
        retry_backoff_base_seconds=_env_float("VPS_RETRY_BACKOFF_BASE_SECONDS", 1.0),
        send_max_batches_per_cycle=_env_int("VPS_SEND_MAX_BATCHES_PER_CYCLE", 3),
    )


def _target_from_dict(data: dict[str, Any]) -> TargetAddress:
    rooms = data.get("rooms") or []
    rooms = [str(x).strip() for x in rooms if str(x).strip()]
    return TargetAddress(
        city=str(data.get("city", "Москва")),
        street=str(data.get("street", "")),
        house=str(data.get("house", "")),
        building=str(data.get("building", "") or "") or None,
        structure=str(data.get("structure", "") or "") or None,
        flat=str(data.get("flat", "") or "") or None,
        rooms=rooms,
        area_min=data.get("area_min"),
        area_max=data.get("area_max"),
        extra_terms=[str(x) for x in data.get("extra_terms", [])],
    )


def _source_from_dict(data: dict[str, Any]) -> SourceConfig:
    return SourceConfig(
        enabled=bool(data.get("enabled", True)),
        kind=str(data.get("kind", "generic_html")),
        urls=list(data.get("urls", [])),
        max_pages=int(data.get("max_pages", 2)),
        max_details=int(data.get("max_details", 50)),
        timeout_sec=int(data.get("timeout_sec", 25)),
        torgi_cat_codes=[str(x) for x in data.get("torgi_cat_codes", [])],
        statuses=[str(x) for x in data.get("statuses", ["PUBLISHED", "APPLICATIONS_SUBMISSION"])],
        verify_ssl=bool(data.get("verify_ssl", True)),
        ca_bundle=str(data.get("ca_bundle", "") or "") or None,
        search_url_templates=[str(x) for x in data.get("search_url_templates", [])],
        source_type=str(data.get("source_type", "") or ""),
    )


def load_config(path: str | Path) -> AppConfig:
    load_env_file(Path(path).with_name(".env"))
    load_env_file(".env")
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    telegram_raw = raw.get("telegram", {}) or {}
    telegram = TelegramConfig(
        enabled=bool(telegram_raw.get("enabled", False)),
        bot_token=str(telegram_raw.get("bot_token", "")),
        chat_id=str(telegram_raw.get("chat_id", "")),
        disable_notification=bool(telegram_raw.get("disable_notification", False)),
    )

    sources_raw = raw.get("sources", {}) or {}
    sources = {name: _source_from_dict(cfg or {}) for name, cfg in sources_raw.items()}

    db_path = str(raw.get("db_path", "data/auction_monitor.sqlite3"))
    return AppConfig(
        target=_target_from_dict(raw.get("target", {}) or {}),
        min_score_notify=int(raw.get("min_score_notify", 45)),
        db_path=db_path,
        check_interval_minutes=int(raw.get("check_interval_minutes", 180)),
        user_agent=str(raw.get("user_agent", "Mozilla/5.0 auction-monitor/1.0 (+personal use)")),
        keywords=[str(x) for x in raw.get("keywords", [])] or AppConfig(target=TargetAddress()).keywords,
        exclude_keywords=[str(x) for x in raw.get("exclude_keywords", [])] or AppConfig(target=TargetAddress()).exclude_keywords,
        telegram=telegram,
        sources=sources,
        search_queries_override=[str(x) for x in raw.get("search_queries", [])],
        vps=_vps_from_env(db_path),
    )


def apply_remote_config(config: AppConfig, data: dict[str, Any]) -> AppConfig:
    """Apply VPS-provided settings to the in-memory config for the current run."""
    if "target" in data and isinstance(data["target"], dict):
        config.target = _target_from_dict(data["target"])
    if "min_score_notify" in data:
        config.min_score_notify = int(data["min_score_notify"])
    if "check_interval_minutes" in data:
        config.check_interval_minutes = int(data["check_interval_minutes"])
    if "user_agent" in data:
        config.user_agent = str(data["user_agent"])
    if "keywords" in data and isinstance(data["keywords"], list):
        config.keywords = [str(x) for x in data["keywords"]]
    if "exclude_keywords" in data and isinstance(data["exclude_keywords"], list):
        config.exclude_keywords = [str(x) for x in data["exclude_keywords"]]
    if "search_queries" in data and isinstance(data["search_queries"], list):
        config.search_queries_override = [str(x) for x in data["search_queries"] if str(x).strip()]
    if "sources" in data and isinstance(data["sources"], dict):
        config.sources = {name: _source_from_dict(cfg or {}) for name, cfg in data["sources"].items()}
    return config
