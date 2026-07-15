from __future__ import annotations

import io
import logging
from collections.abc import Iterable
from urllib.parse import urlencode

import openpyxl
import requests
from requests.exceptions import SSLError
import certifi

from auction_monitor.config import SourceConfig
from auction_monitor.models import AuctionLot
from auction_monitor.sources.base import Source

log = logging.getLogger(__name__)


class TorgiGovExcelSource(Source):
    """Источник ГИС Торги через публичную выгрузку Excel.

    На torgi.gov.ru есть публичный endpoint export/excel, который отдаёт таблицу
    найденных лотов. Это устойчивее, чем парсить SPA-интерфейс браузера.
    """

    name = "torgi.gov"
    BASE_URL = "https://torgi.gov.ru/new/api/public/lotcards/export/excel"

    def __init__(self, config: SourceConfig, user_agent: str):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.verify: bool | str = self._ssl_verify_value()
        self._ssl_failed = False

    def _ssl_verify_value(self) -> bool | str:
        """Return value for requests verify=.

        By default we use certifi CA bundle explicitly. This avoids many
        container/Windows installations where Python cannot locate system CA
        certificates. Set verify_ssl: false in config only as a last resort.
        """
        if not self.config.verify_ssl:
            log.warning("torgi.gov SSL verification is disabled by config. Use only temporarily.")
            return False
        if self.config.ca_bundle:
            return self.config.ca_bundle
        return certifi.where()

    def _request_excel(self, text: str, cat_code: str | None) -> bytes | None:
        params = {
            "byFirstVersion": "true",
            "matchPhrase": "false",
            "sort": "firstVersionPublicationDate,desc",
            "text": text,
            "lotStatus": ",".join(self.config.statuses),
            # dynSubjRF специально не задаём: его значение на портале может отличаться.
            # Московский адрес всё равно отфильтруется matcher'ом.
        }
        if cat_code:
            params["catCode"] = cat_code
        url = self.BASE_URL + "?" + urlencode(params, doseq=False)
        try:
            r = self.session.get(url, timeout=self.config.timeout_sec, verify=self.verify)
            r.raise_for_status()
            content_type = r.headers.get("content-type", "")
            if "spreadsheet" not in content_type and not r.content.startswith(b"PK"):
                log.warning("torgi.gov returned non-xlsx content for %r: %s", text, content_type)
            return r.content
        except SSLError as exc:
            self._ssl_failed = True
            log.error(
                "torgi.gov SSL certificate check failed. "
                "Install/update CA certificates or set sources.torgi_gov.ca_bundle. "
                "Temporary fallback: sources.torgi_gov.verify_ssl=false. Original error: %s",
                exc,
            )
            return None
        except Exception as exc:  # noqa: BLE001
            log.warning("torgi.gov export failed for %r: %s", text, exc)
            return None

    @staticmethod
    def _cell(row: dict[str, object], *names: str) -> str:
        for name in names:
            value = row.get(name)
            if value is not None:
                return str(value).strip()
        # loose search by partial header
        lower = {str(k).lower(): v for k, v in row.items()}
        for name in names:
            nl = name.lower()
            for k, v in lower.items():
                if nl in k and v is not None:
                    return str(v).strip()
        return ""

    def _parse_xlsx(self, payload: bytes) -> list[AuctionLot]:
        wb = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        headers_raw = next(rows, None)
        if not headers_raw:
            return []
        headers = [str(x).strip() if x is not None else f"col_{i}" for i, x in enumerate(headers_raw)]
        lots: list[AuctionLot] = []
        for values in rows:
            row = {headers[i]: values[i] for i in range(min(len(headers), len(values))) if values[i] is not None}
            if not row:
                continue
            lot_no = self._cell(row, "Номер лота", "lotNumber")
            title = self._cell(row, "Описание лота", "Предмет торгов", "Наименование")
            address = self._cell(row, "Местонахождение имущества", "Адрес", "Место нахождения")
            link = self._cell(row, "Ссылка на лот", "Ссылка на лот в ОЧ Реестра лотов", "URL")
            status = self._cell(row, "Статус лота", "Статус")
            price = self._cell(row, "Начальная цена", "Начальная цена договора", "Цена")
            bid = self._cell(row, "Дата и время окончания подачи заявок", "Срок подачи заявок", "Дата окончания приема заявок")
            published = self._cell(row, "Дата публикации", "Дата размещения")
            text = "\n".join(f"{k}: {v}" for k, v in row.items())
            lots.append(AuctionLot(
                source=self.name,
                lot_id=lot_no,
                title=title[:300],
                address=address[:500],
                url=link,
                text=text[:20000],
                status=status,
                price=price,
                bid_period=bid,
                published_at=published,
                source_type=self.config.source_type,
                raw={str(k): str(v) for k, v in row.items()},
            ))
        return lots

    def fetch(self, queries: list[str]) -> Iterable[AuctionLot]:
        cat_codes = self.config.torgi_cat_codes or [None]
        seen: set[str] = set()
        for query in queries:
            if self._ssl_failed:
                log.warning("torgi.gov source skipped for this run because SSL verification failed")
                return
            for cat_code in cat_codes:
                payload = self._request_excel(query, cat_code)
                if not payload:
                    continue
                try:
                    lots = self._parse_xlsx(payload)
                except Exception as exc:  # noqa: BLE001
                    log.warning("cannot parse torgi.gov xlsx for %r: %s", query, exc)
                    continue
                for lot in lots:
                    sid = lot.stable_id()
                    if sid not in seen:
                        seen.add(sid)
                        yield lot
