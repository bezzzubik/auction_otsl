from auction_monitor.config import AppConfig, TargetAddress
from auction_monitor.matcher import AddressMatcher
from auction_monitor.models import AuctionLot


def cfg():
    return AppConfig(
        target=TargetAddress(
            city="Москва",
            street="ул. Красный Казанец",
            house="13",
            flat="198",
            rooms=["1", "2"],
        ),
        min_score_notify=45,
        sources={},
    )


def test_match_whole_apartment():
    lot = AuctionLot(
        source="test",
        title="Квартира 4-комн. квартира на продажу",
        url="https://example.test/1",
        text="Адрес: Восточный административный округ, Вешняки, ул. Красный Казанец, д. 13, этаж 5, кв.198",
    )
    res = AddressMatcher(cfg()).match(lot)
    assert res.matched
    assert res.score >= 80


def test_match_several_rooms():
    lot = AuctionLot(
        source="test",
        title="Комнаты 1 и 2 в квартире",
        url="https://example.test/2",
        text="Москва, улица Красный Казанец, дом 13, квартира 198, комнаты 1 2, жилое помещение",
    )
    res = AddressMatcher(cfg()).match(lot)
    assert res.matched
    assert res.confidence == "high"


def test_wrong_house_rejected():
    lot = AuctionLot(
        source="test",
        title="Комната",
        url="https://example.test/3",
        text="Москва, улица Красный Казанец, дом 14, квартира 198, комната 1",
    )
    res = AddressMatcher(cfg()).match(lot)
    assert not res.matched
