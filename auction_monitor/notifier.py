from __future__ import annotations

import html
import logging
from typing import Protocol

import requests

from .config import TelegramConfig
from .models import AuctionLot, MatchResult

log = logging.getLogger(__name__)


class Notifier(Protocol):
    def notify(self, lot: AuctionLot, result: MatchResult) -> None: ...


def format_message(lot: AuctionLot, result: MatchResult) -> str:
    reasons = "\n".join(f"• {html.escape(x)}" for x in result.reasons) or "• совпадение по адресу"
    warnings = "\n".join(f"⚠️ {html.escape(x)}" for x in result.warnings)
    chunks = [
        "🏠 <b>Найден возможный лот по адресу</b>",
        f"<b>Источник:</b> {html.escape(lot.source)}",
        f"<b>Уверенность:</b> {html.escape(result.confidence)} / score={result.score}",
        f"<b>Название:</b> {html.escape(lot.title or 'без названия')}",
    ]
    if lot.source_type:
        chunks.append(f"<b>Тип источника:</b> {html.escape(lot.source_type)}")
    if lot.address:
        chunks.append(f"<b>Адрес:</b> {html.escape(lot.address)}")
    if lot.price:
        chunks.append(f"<b>Цена:</b> {html.escape(lot.price)}")
    if lot.bid_period:
        chunks.append(f"<b>Приём заявок:</b> {html.escape(lot.bid_period)}")
    if lot.status:
        chunks.append(f"<b>Статус:</b> {html.escape(lot.status)}")
    chunks.append("<b>Почему найдено:</b>\n" + reasons)
    if warnings:
        chunks.append(warnings)
    if lot.url:
        chunks.append(f"<a href=\"{html.escape(lot.url)}\">Открыть лот</a>")
    return "\n\n".join(chunks)


class ConsoleNotifier:
    def notify(self, lot: AuctionLot, result: MatchResult) -> None:
        print("=" * 80)
        print(format_message(lot, result).replace("<br>", "\n"))
        print(lot.url)


class TelegramNotifier:
    def __init__(self, config: TelegramConfig, timeout_sec: int = 20):
        if not config.bot_token or not config.chat_id:
            raise ValueError("Для Telegram нужны bot_token и chat_id")
        self.config = config
        self.timeout_sec = timeout_sec

    def notify(self, lot: AuctionLot, result: MatchResult) -> None:
        url = f"https://api.telegram.org/bot{self.config.bot_token}/sendMessage"
        payload = {
            "chat_id": self.config.chat_id,
            "text": format_message(lot, result),
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
            "disable_notification": self.config.disable_notification,
        }
        resp = requests.post(url, json=payload, timeout=self.timeout_sec)
        if resp.status_code >= 400:
            log.error("Telegram error %s: %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()
