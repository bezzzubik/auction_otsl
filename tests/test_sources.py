from auction_monitor.config import SourceConfig
from auction_monitor.sources.factory import make_source
from auction_monitor.sources.generic_html import GenericHtmlSource


def test_factory_additional_sources():
    kinds = [
        "kp_ugs",
        "rosim_fiol",
        "fssp",
        "fedresurs",
        "sberbank_ast",
        "rts_tender",
        "rad_lot_online",
        "mets",
        "domrf",
        "mosrealstroy",
        "tbankrot",
    ]
    for kind in kinds:
        src = make_source(kind, SourceConfig(kind=kind), "test-agent")
        assert isinstance(src, GenericHtmlSource)


def test_generic_html_search_url_templates_are_encoded():
    cfg = SourceConfig(
        kind="generic_html",
        urls=["https://example.test/lots"],
        search_url_templates=["https://example.test/search?q={query}"],
    )
    src = GenericHtmlSource("test", cfg, "test-agent")
    urls = src._base_urls_for_queries(["Сумской проезд 12 к 3"])
    assert "https://example.test/lots" in urls
    assert "https://example.test/search?q=%D0%A1%D1%83%D0%BC%D1%81%D0%BA%D0%BE%D0%B9+%D0%BF%D1%80%D0%BE%D0%B5%D0%B7%D0%B4+12+%D0%BA+3" in urls
