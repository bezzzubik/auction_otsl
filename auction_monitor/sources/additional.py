from __future__ import annotations

from auction_monitor.config import SourceConfig
from auction_monitor.sources.generic_html import GenericHtmlSource


class KpUgsSource(GenericHtmlSource):
    """КП УГС / связанные городские продажи.

    Обычно городские объекты удобнее искать через investmoscow, но отдельный
    источник полезен как дополнительная витрина и контрольная проверка.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "city_property"
        if not config.urls:
            config.urls = [
                "https://kpugs.ru/",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://kpugs.ru/?s={query}",
            ]
        super().__init__("kp_ugs", config, user_agent)


class RosimFiolSource(GenericHtmlSource):
    """Маркетплейс государственного имущества Росимущества / ФИОЛ."""

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "federal_property"
        if not config.urls:
            config.urls = [
                "https://fiol.rosim.gov.ru/mk/",
                "https://rosim.gov.ru/activity/prodazha-imushhestva/",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://fiol.rosim.gov.ru/mk/?text={query}",
                "https://fiol.rosim.gov.ru/mk/?search={query}",
            ]
        super().__init__("rosim_fiol", config, user_agent)


class FsspSource(GenericHtmlSource):
    """ФССП: извещения о проведении публичных торгов.

    У ФССП встречаются карточки с описанием имущества и адресом. Адаптер
    использует HTML-обход списка и карточек как best-effort fallback.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "arrested_property"
        if not config.urls:
            config.urls = [
                "https://fssp.gov.ru/iss/izveshheniya-o-provedenii-publichnyh-torgov/torgi_new",
                "https://fssp.gov.ru/iss/izveshheniya-o-provedenii-publichnyh-torgov/torgi",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://fssp.gov.ru/iss/izveshheniya-o-provedenii-publichnyh-torgov/torgi_new?text={query}",
                "https://fssp.gov.ru/iss/izveshheniya-o-provedenii-publichnyh-torgov/torgi?text={query}",
            ]
        super().__init__("fssp", config, user_agent)


class FedresursSource(GenericHtmlSource):
    """Федресурс / ЕФРСБ: торги по банкротству.

    В старой HTML-версии карточки торгов часто индексируются и доступны как
    old.bankrot.fedresurs.ru/TradeCard.aspx. Источник работает best-effort.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "bankruptcy"
        if not config.urls:
            config.urls = [
                "https://bankrot.fedresurs.ru/",
                "https://old.bankrot.fedresurs.ru/TradeList.aspx",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://old.bankrot.fedresurs.ru/TradeList.aspx?searchString={query}",
                "https://bankrot.fedresurs.ru/search?text={query}",
            ]
        super().__init__("fedresurs", config, user_agent)


class SberbankAstSource(GenericHtmlSource):
    """Сбербанк-АСТ: банкротство и имущественные торги."""

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "bankruptcy_or_collateral"
        if not config.urls:
            config.urls = [
                "https://utp.sberbank-ast.ru/Bankruptcy/List/BidListProperty",
                "https://utp.sberbank-ast.ru/Bankruptcy/List/BidList",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://utp.sberbank-ast.ru/Bankruptcy/List/BidListProperty?search={query}",
                "https://utp.sberbank-ast.ru/Bankruptcy/List/BidList?search={query}",
            ]
        super().__init__("sberbank_ast", config, user_agent)


class RtsTenderSource(GenericHtmlSource):
    """РТС-Тендер / имущественные торги.

    Подключён как HTML fallback: сайт может менять разделы и часть данных может
    грузиться JavaScript'ом. Для точного покрытия используйте также ГИС Торги.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "etp_direct"
        if not config.urls:
            config.urls = [
                "https://www.rts-tender.ru/",
                "https://www.rts-tender.ru/property-sales",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://www.rts-tender.ru/search?query={query}",
            ]
        super().__init__("rts_tender", config, user_agent)


class RadLotOnlineSource(GenericHtmlSource):
    """РАД / Lot-online."""

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "auction_house"
        if not config.urls:
            config.urls = [
                "https://auction-house.ru/catalog/",
                "https://lot-online.ru/",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://auction-house.ru/catalog/?q={query}",
                "https://lot-online.ru/search?query={query}",
            ]
        super().__init__("rad_lot_online", config, user_agent)


class MetsSource(GenericHtmlSource):
    """МЭТС: банкротные торги, квартиры/комнаты.

    В конфиге по умолчанию стоят готовые витрины по квартирам и комнатам. Они
    часто содержат в HTML адреса, номера квартир и комнат.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "bankruptcy"
        if not config.urls:
            config.urls = [
                # Комнаты в Москве, категория комнат, регион Москва.
                "https://m-ets.ru/search?q=eyJsb3RzIjoi0LrQvtC80L3QsNGC0LAiLCJzZWFyY2hfY2F0ZWdvcnkiOiIzNiwzNCwzOSIsInN0YXRbXSI6WyIwIiwiMSIsIjIiLCIzIiwiNCIsIjUiLCI2IiwiNyIsIjgiXSwieHJlZ2lvbltdIjpbIjc3Il19&sp=7qr7",
                # Квартиры.
                "https://m-ets.ru/search?q=eyJzZWFyY2hfY2F0ZWdvcnkiOiIzNiJ9&sp=7qr7",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://m-ets.ru/search?search={query}",
                "https://m-ets.ru/search?text={query}",
            ]
        super().__init__("mets", config, user_agent)


class DomRfSource(GenericHtmlSource):
    """ДОМ.РФ: залоговая недвижимость."""

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "collateral_property"
        if not config.urls:
            config.urls = [
                "https://xn--d1aqf.xn--p1ai/property/",
                "https://xn--d1aqf.xn--p1ai/property/about/",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://xn--d1aqf.xn--p1ai/property/?search={query}",
                "https://xn--d1aqf.xn--p1ai/property/?q={query}",
            ]
        super().__init__("domrf", config, user_agent)


class MosrealstroySource(GenericHtmlSource):
    """Мосреалстрой: дополнительная московская витрина."""

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "city_property"
        if not config.urls:
            config.urls = [
                "https://mosrealstroy.ru/",
                "https://mosrealstroy.ru/zhilye-kompleksy/",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://mosrealstroy.ru/?s={query}",
            ]
        super().__init__("mosrealstroy", config, user_agent)


class TBankrotSource(GenericHtmlSource):
    """tbankrot.ru: дополнительный агрегатор банкротных торгов.

    Это не первичный официальный источник, но удобен для поиска дублей по адресу.
    """

    def __init__(self, config: SourceConfig, user_agent: str):
        config.source_type = config.source_type or "bankruptcy_aggregator"
        if not config.urls:
            config.urls = [
                "https://tbankrot.ru/ss/%D0%9A%D0%BE%D0%BC%D0%BD%D0%B0%D1%82%D0%B0",
                "https://tbankrot.ru/ss/%D0%9A%D0%B2%D0%B0%D1%80%D1%82%D0%B8%D1%80%D0%B0",
            ]
        if not config.search_url_templates:
            config.search_url_templates = [
                "https://tbankrot.ru/search?text={query}",
            ]
        super().__init__("tbankrot", config, user_agent)
