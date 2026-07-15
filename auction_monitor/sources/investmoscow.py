from __future__ import annotations

from auction_monitor.config import SourceConfig
from auction_monitor.sources.generic_html import GenericHtmlSource


class InvestMoscowSource(GenericHtmlSource):
    """Адаптер для investmoscow.ru.

    Инвестпортал отдаёт список объектов в HTML, поэтому базовый HTML-парсер
    здесь подходит. В конфиге лучше указать сразу страницы комнат, квартир и долей.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        if not config.urls:
            config.urls = [
                "https://investmoscow.ru/tenders/dlya-zhitelej-komnata",
                "https://investmoscow.ru/tenders/dlya-zhitelej-kvartira",
                "https://investmoscow.ru/tenders/",
            ]
        super().__init__("investmoscow", config, user_agent)
