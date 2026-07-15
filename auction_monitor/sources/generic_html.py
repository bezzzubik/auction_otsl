from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from urllib.parse import parse_qsl, quote_plus, urlencode, urljoin, urlparse, urlunparse

import requests
import certifi
from bs4 import BeautifulSoup

from auction_monitor.config import SourceConfig
from auction_monitor.models import AuctionLot
from auction_monitor.normalize import normalize_text
from auction_monitor.sources.base import Source

log = logging.getLogger(__name__)


class GenericHtmlSource(Source):
    """Универсальный HTML-адаптер.

    Он не знает внутренний API площадки. Используется как безопасный fallback:
    открывает страницы из конфига, ищет ссылки на карточки и забирает текст карточек.
    """

    def __init__(self, name: str, config: SourceConfig, user_agent: str):
        self.name = name
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        if not self.config.verify_ssl:
            log.warning("%s: SSL verification is disabled by config. Use only temporarily.", self.name)
            self.verify: bool | str = False
        elif self.config.ca_bundle:
            self.verify = self.config.ca_bundle
        else:
            self.verify = certifi.where()

    def _get(self, url: str) -> str | None:
        try:
            r = self.session.get(url, timeout=self.config.timeout_sec, verify=self.verify)
            r.raise_for_status()
            return r.text
        except Exception as exc:  # noqa: BLE001
            log.warning("%s: cannot fetch %s: %s", self.name, url, exc)
            return None

    def _url_from_template(self, template: str, query: str) -> str:
        return template.replace("{query}", quote_plus(query))

    def _base_urls_for_queries(self, queries: list[str]) -> list[str]:
        urls = list(self.config.urls)
        for template in self.config.search_url_templates:
            for query in queries:
                urls.append(self._url_from_template(template, query))
        seen: set[str] = set()
        out: list[str] = []
        for url in urls:
            if url and url not in seen:
                out.append(url)
                seen.add(url)
        return out

    def _page_urls(self, base_url: str) -> list[str]:
        urls = [base_url]
        if self.config.max_pages <= 1:
            return urls
        parsed = urlparse(base_url)
        q = dict(parse_qsl(parsed.query))
        for page in range(2, self.config.max_pages + 1):
            for key in ("page", "p"):
                q2 = q.copy()
                q2[key] = str(page)
                urls.append(urlunparse(parsed._replace(query=urlencode(q2, doseq=True))))
        return urls

    @staticmethod
    def _visible_text(soup: BeautifulSoup) -> str:
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        return " ".join(soup.get_text(" ", strip=True).split())

    def _extract_lot_links(self, page_url: str, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        links: list[str] = []
        for a in soup.find_all("a", href=True):
            href = str(a["href"])
            text = normalize_text(a.get_text(" ", strip=True))
            href_norm = href.lower()
            if any(marker in href_norm for marker in ["/tenders/tender/", "/notice/", "/lot", "/auction/"]):
                links.append(urljoin(page_url, href))
            elif any(word in text for word in ["подробнее", "лот", "квартира", "комната"]):
                # Не добавляем совсем общие ссылки. Этот блок нужен для площадок,
                # где карточка имеет неочевидный URL.
                abs_url = urljoin(page_url, href)
                if urlparse(abs_url).netloc == urlparse(page_url).netloc:
                    links.append(abs_url)
        # preserve order + unique
        seen = set()
        out = []
        for x in links:
            if x not in seen:
                out.append(x); seen.add(x)
        return out

    def _lot_from_html(self, url: str, html: str) -> AuctionLot:
        soup = BeautifulSoup(html, "html.parser")
        title = ""
        if soup.title and soup.title.string:
            title = soup.title.string.strip()
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(" ", strip=True) or title
        text = self._visible_text(soup)
        address = ""
        m = re.search(r"Адрес:\s*(.*?)(?:\s+(?:Этаж|Приём|Прием|Цена|Назначение):|$)", text, re.IGNORECASE)
        if m:
            address = m.group(1).strip()
        price = ""
        pm = re.search(r"([0-9\s]+(?:₽|руб\.?))", text, re.IGNORECASE)
        if pm:
            price = " ".join(pm.group(1).split())
        bid = ""
        bm = re.search(r"При[её]м заявок:\s*(.*?)(?:\s+Об объекте|\s+Вопросы|$)", text, re.IGNORECASE)
        if bm:
            bid = bm.group(1).strip()[:250]
        lot_id = ""
        im = re.search(r"/(?:tender|lot|notice)/(\d+)", url)
        if im:
            lot_id = im.group(1)
        return AuctionLot(
            source=self.name,
            title=title[:300],
            url=url,
            text=text[:15000],
            address=address[:500],
            price=price[:100],
            bid_period=bid,
            lot_id=lot_id,
            source_type=self.config.source_type,
        )

    def fetch(self, queries: list[str]) -> Iterable[AuctionLot]:
        # Обычные urls обходятся как витрины, search_url_templates превращаются
        # в поисковые URL для каждого сгенерированного адресного запроса.
        seen_links: set[str] = set()
        details_count = 0
        for base_url in self._base_urls_for_queries(queries):
            for page_url in self._page_urls(base_url):
                html = self._get(page_url)
                if not html:
                    continue
                # Снимок страницы тоже может содержать карточки списка.
                yield self._lot_from_html(page_url, html)

                for link in self._extract_lot_links(page_url, html):
                    if link in seen_links:
                        continue
                    seen_links.add(link)
                    details_count += 1
                    if details_count > self.config.max_details:
                        return
                    detail_html = self._get(link)
                    if detail_html:
                        yield self._lot_from_html(link, detail_html)
