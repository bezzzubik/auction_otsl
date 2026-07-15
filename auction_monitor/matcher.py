from __future__ import annotations

from .config import AppConfig
from .models import AuctionLot, MatchResult
from .normalize import (
    contains_any,
    find_building,
    find_flat,
    find_house,
    find_rooms,
    find_structure,
    has_phrase,
    is_room_or_share,
    is_whole_apartment,
    normalize_target,
    normalize_text,
)


class AddressMatcher:
    def __init__(self, config: AppConfig):
        self.config = config
        self.target = normalize_target(config.target)
        self.keywords_norm = [normalize_text(x) for x in config.keywords]
        self.exclude_norm = [normalize_text(x) for x in config.exclude_keywords]

    def generated_search_queries(self) -> list[str]:
        if self.config.search_queries_override:
            return sorted({q.strip() for q in self.config.search_queries_override if q.strip()})
        t = self.config.target
        parts = [t.street, t.house]
        if t.building:
            parts.extend(["корпус", t.building])
        if t.structure:
            parts.extend(["строение", t.structure])
        base = " ".join(p for p in parts if p)
        queries = {
            base,
            f"{t.street} {t.house}",
            f"{t.street} дом {t.house}",
        }
        if t.building:
            queries.add(f"{t.street} {t.house} к {t.building}")
            queries.add(f"{t.street} {t.house} корпус {t.building}")
        if t.flat:
            queries.add(f"{base} квартира {t.flat}")
            queries.add(f"{t.street} {t.house} квартира {t.flat}")
        for room in t.rooms:
            queries.add(f"{base} комната {room}")
        for word in ["комната", "комнаты", "жилое помещение", "квартира", "доля"]:
            queries.add(f"{base} {word}")
        for term in t.extra_terms:
            queries.add(f"{base} {term}")
        return [q.strip() for q in sorted(queries) if q and q.strip()]

    def match(self, lot: AuctionLot) -> MatchResult:
        text_norm = normalize_text(lot.combined_text())
        score = 0
        reasons: list[str] = []
        warnings: list[str] = []

        # Исключаем явный мусор, но не слишком агрессивно: "нежилое помещение" может встречаться
        # в общих меню сайта, поэтому исключение действует только при отсутствии жилых признаков.
        has_living_keyword = is_room_or_share(text_norm) or is_whole_apartment(text_norm)
        if contains_any(text_norm, self.exclude_norm) and not has_living_keyword:
            return MatchResult(False, 0, "none", [], ["объект похож на нерелевантную категорию"])

        if self.target.city and has_phrase(text_norm, self.target.city):
            score += 3
            reasons.append(f"город: {self.config.target.city}")

        street_ok = False
        for variant in self.target.street_variants:
            if has_phrase(text_norm, variant):
                street_ok = True
                break
        if street_ok:
            score += 30
            reasons.append(f"улица/адресная часть: {self.config.target.street}")
        else:
            # Без улицы/основной адресной части это почти всегда ложное совпадение.
            return MatchResult(False, 0, "none", [], ["не совпала улица/основная адресная часть"])

        houses = find_house(text_norm)
        if self.target.house in houses or has_phrase(text_norm, f"дом {self.target.house}"):
            score += 25
            reasons.append(f"дом: {self.config.target.house}")
        else:
            return MatchResult(False, score, "none", reasons, ["не совпал номер дома"])

        if self.target.building:
            buildings = find_building(text_norm)
            if self.target.building in buildings or has_phrase(text_norm, f"корпус {self.target.building}"):
                score += 12
                reasons.append(f"корпус: {self.config.target.building}")
            else:
                warnings.append("корпус не найден или не совпал; это может быть групповой лот по дому")
                score -= 5

        if self.target.structure:
            structures = find_structure(text_norm)
            if self.target.structure in structures or has_phrase(text_norm, f"строение {self.target.structure}"):
                score += 10
                reasons.append(f"строение: {self.config.target.structure}")
            else:
                warnings.append("строение не найдено или не совпало")
                score -= 5

        flat_found = find_flat(text_norm)
        if self.target.flat:
            if self.target.flat in flat_found or has_phrase(text_norm, f"квартира {self.target.flat}"):
                score += 18
                reasons.append(f"квартира: {self.config.target.flat}")
            else:
                warnings.append("номер квартиры не найден; возможно, карточка содержит только адрес дома")

        rooms_found = find_rooms(text_norm)
        if self.target.rooms:
            overlap = self.target.rooms & rooms_found
            if overlap:
                score += 12 + 5 * len(overlap)
                reasons.append("комнаты: совпали " + ", ".join(sorted(overlap)))
                if self.target.rooms <= rooms_found:
                    score += 8
                    reasons.append("все целевые комнаты входят в найденный лот")
            elif is_room_or_share(text_norm):
                score += 8
                warnings.append("объект похож на комнату/долю, но номера комнат в тексте не найдены")

        if is_whole_apartment(text_norm):
            score += 14
            reasons.append("тип объекта: квартира целиком или карточка квартиры")

        if is_room_or_share(text_norm):
            score += 12
            reasons.append("тип объекта: комната / комнаты / доля / жилое помещение")

        for term in self.target.extra_terms:
            if has_phrase(text_norm, term):
                score += 5
                reasons.append(f"доп. признак: {term}")

        if contains_any(text_norm, self.keywords_norm):
            score += 5
            reasons.append("есть жилищные ключевые слова")

        if score >= 80:
            confidence = "high"
        elif score >= 60:
            confidence = "medium"
        elif score >= self.config.min_score_notify:
            confidence = "low"
        else:
            confidence = "none"

        return MatchResult(score >= self.config.min_score_notify, max(score, 0), confidence, reasons, warnings)
