from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .config import TargetAddress


RE_SPACES = re.compile(r"\s+")
RE_NOT_WORD = re.compile(r"[^0-9a-zа-яё/\-\s]+", re.IGNORECASE)

# Важно: замены сделаны так, чтобы и "ул.", и "улица" давали один вид.
REPLACEMENTS = [
    (r"\bг\.?\b", " город "),
    (r"\bул\.?\b", " улица "),
    (r"\bпр-?т\.?\b", " проспект "),
    (r"\bпросп\.?\b", " проспект "),
    (r"\bпер\.?\b", " переулок "),
    (r"\bш\.?\b", " шоссе "),
    (r"\bб-?р\.?\b", " бульвар "),
    (r"\bбул\.?\b", " бульвар "),
    (r"\bнаб\.?\b", " набережная "),
    (r"\bпл\.?\b", " площадь "),
    (r"\bд\.?\b", " дом "),
    (r"\bдомовл\.?\b", " домовладение "),
    (r"\bк\.?\b", " корпус "),
    (r"\bкорп\.?\b", " корпус "),
    (r"\bстр\.?\b", " строение "),
    (r"\bстроен\.?\b", " строение "),
    (r"\bкв\.?\b", " квартира "),
    (r"\bкварт\.?\b", " квартира "),
    (r"\bкомн\.?\b", " комната "),
    (r"\bпом\.?\b", " помещение "),
    (r"\bм/м\b", " машиноместо "),
]

STREET_TYPES = {
    "улица",
    "проспект",
    "переулок",
    "шоссе",
    "бульвар",
    "набережная",
    "площадь",
    "проезд",
    "тупик",
    "аллея",
    "линия",
}


@dataclass(slots=True)
class NormalizedTarget:
    city: str
    street: str
    street_variants: list[str]
    house: str
    building: str | None
    structure: str | None
    flat: str | None
    rooms: set[str]
    extra_terms: list[str]


def normalize_text(text: str) -> str:
    text = (text or "").lower().replace("ё", "е")
    text = text.replace("№", " ")
    text = text.replace("–", "-").replace("—", "-")
    for pattern, repl in REPLACEMENTS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    text = RE_NOT_WORD.sub(" ", text)
    text = RE_SPACES.sub(" ", text).strip()
    return text


def compact_num(value: str | None) -> str | None:
    if value is None:
        return None
    value = normalize_text(str(value))
    value = value.replace(" ", "")
    return value or None


def street_variants(street: str) -> list[str]:
    s = normalize_text(street)
    if not s:
        return []
    parts = s.split()
    variants = {s}
    # "красный казанец улица" <-> "улица красный казанец"
    for typ in STREET_TYPES:
        if parts and parts[0] == typ:
            variants.add(" ".join(parts[1:] + [typ]).strip())
        if parts and parts[-1] == typ:
            variants.add(" ".join([typ] + parts[:-1]).strip())
    # Часто в описании улица записана без типа.
    without_type = [p for p in parts if p not in STREET_TYPES]
    if without_type:
        variants.add(" ".join(without_type))
    return sorted(v for v in variants if v)


def normalize_target(target: TargetAddress) -> NormalizedTarget:
    return NormalizedTarget(
        city=normalize_text(target.city),
        street=normalize_text(target.street),
        street_variants=street_variants(target.street),
        house=compact_num(target.house) or "",
        building=compact_num(target.building),
        structure=compact_num(target.structure),
        flat=compact_num(target.flat),
        rooms={compact_num(r) or "" for r in target.rooms if compact_num(r)},
        extra_terms=[normalize_text(x) for x in target.extra_terms if normalize_text(x)],
    )


def has_phrase(text_norm: str, phrase_norm: str) -> bool:
    if not phrase_norm:
        return False
    return f" {phrase_norm} " in f" {text_norm} "


def contains_any(text_norm: str, phrases: Iterable[str]) -> bool:
    return any(has_phrase(text_norm, normalize_text(p)) for p in phrases)


def number_after_labels(text_norm: str, labels: Iterable[str]) -> set[str]:
    labels_re = "|".join(re.escape(normalize_text(x)) for x in labels)
    if not labels_re:
        return set()
    # пример: "дом 10 корпус 2", "квартира 55", "комнаты 1 2", "комната 1/2"
    pattern = re.compile(rf"(?:{labels_re})\s+([0-9]+[а-яa-z]?(?:/[0-9]+[а-яa-z]?)?)")
    return {m.group(1).replace(" ", "") for m in pattern.finditer(text_norm)}


def find_house(text_norm: str) -> set[str]:
    return number_after_labels(text_norm, ["дом", "домовладение"])


def find_building(text_norm: str) -> set[str]:
    return number_after_labels(text_norm, ["корпус"])


def find_structure(text_norm: str) -> set[str]:
    return number_after_labels(text_norm, ["строение"])


def find_flat(text_norm: str) -> set[str]:
    return number_after_labels(text_norm, ["квартира"])


def find_rooms(text_norm: str) -> set[str]:
    rooms: set[str] = set()
    # "комната 1", "комнаты 1 2", "комнаты 1, 2" после normalize -> "комнаты 1 2"
    for m in re.finditer(r"комнат[аы]?\s+((?:[0-9]+[а-яa-z]?\s*){1,8})", text_norm):
        for n in re.findall(r"[0-9]+[а-яa-z]?", m.group(1)):
            rooms.add(n)
    # "жилые комнаты №1 и №2" после normalize -> "жилые комнаты 1 и 2"
    for m in re.finditer(r"комнаты?\s+([0-9]+[а-яa-z]?)(?:\s+и\s+|\s+)([0-9]+[а-яa-z]?)", text_norm):
        rooms.add(m.group(1)); rooms.add(m.group(2))
    return rooms


def is_whole_apartment(text_norm: str) -> bool:
    return any(has_phrase(text_norm, p) for p in [
        "квартира",
        "однокомнатная квартира",
        "двухкомнатная квартира",
        "трехкомнатная квартира",
        "4-комн квартира",
    ])


def is_room_or_share(text_norm: str) -> bool:
    if any(has_phrase(text_norm, p) for p in ["жилое помещение", "доля", "доля в квартире"]):
        return True

    # Не считаем формулировку "4-комн. квартира" комнатой. После нормализации
    # она может выглядеть как "4 комната квартира".
    if re.search(r"\b[0-9]+\s+комната\s+квартира\b", text_norm):
        text_without_room_count = re.sub(r"\b[0-9]+\s+комната\s+квартира\b", " квартира ", text_norm)
    else:
        text_without_room_count = text_norm

    return bool(re.search(r"\bкомнаты?\b", text_without_room_count))
