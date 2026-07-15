from __future__ import annotations

from auction_monitor.config import SourceConfig
from auction_monitor.sources.base import Source
from auction_monitor.sources.generic_html import GenericHtmlSource
from auction_monitor.sources.investmoscow import InvestMoscowSource
from auction_monitor.sources.roseltorg import RoseltorgSource
from auction_monitor.sources.torgi_gov import TorgiGovExcelSource
from auction_monitor.sources.additional import (
    DomRfSource,
    FedresursSource,
    FsspSource,
    KpUgsSource,
    MetsSource,
    MosrealstroySource,
    RadLotOnlineSource,
    RosimFiolSource,
    RtsTenderSource,
    SberbankAstSource,
    TBankrotSource,
)


def make_source(name: str, config: SourceConfig, user_agent: str) -> Source:
    kind = config.kind.lower().strip()
    if kind == "investmoscow":
        return InvestMoscowSource(config, user_agent)
    if kind == "torgi_gov_excel":
        return TorgiGovExcelSource(config, user_agent)
    if kind == "roseltorg":
        return RoseltorgSource(config, user_agent)

    if kind == "kp_ugs":
        return KpUgsSource(config, user_agent)
    if kind == "rosim_fiol":
        return RosimFiolSource(config, user_agent)
    if kind == "fssp":
        return FsspSource(config, user_agent)
    if kind == "fedresurs":
        return FedresursSource(config, user_agent)
    if kind == "sberbank_ast":
        return SberbankAstSource(config, user_agent)
    if kind == "rts_tender":
        return RtsTenderSource(config, user_agent)
    if kind == "rad_lot_online":
        return RadLotOnlineSource(config, user_agent)
    if kind == "mets":
        return MetsSource(config, user_agent)
    if kind == "domrf":
        return DomRfSource(config, user_agent)
    if kind == "mosrealstroy":
        return MosrealstroySource(config, user_agent)
    if kind == "tbankrot":
        return TBankrotSource(config, user_agent)
    if kind == "generic_html":
        return GenericHtmlSource(name, config, user_agent)
    raise ValueError(f"Unknown source kind: {config.kind}")
