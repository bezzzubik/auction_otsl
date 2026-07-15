from __future__ import annotations

from auction_monitor.config import SourceConfig
from auction_monitor.sources.generic_html import GenericHtmlSource


class RoseltorgSource(GenericHtmlSource):
    """HTML-fallback для roseltorg.ru.

    Росэлторг часто меняет фронтенд, поэтому этот адаптер намеренно простой:
    он читает видимый HTML и ссылки на детальные карточки. Если понадобится,
    сюда можно добавить конкретный API-эндпоинт площадки, не меняя остальной проект.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        if not config.urls:
            config.urls = [
                "https://www.roseltorg.ru/imuschestvo/nedvizhimost/kvartiry",
                "https://www.roseltorg.ru/search/sale",
            ]
        super().__init__("roseltorg", config, user_agent)
