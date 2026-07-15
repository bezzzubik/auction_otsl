# Auction Monitor: поиск комнаты/квартиры на торгах по адресу

Проект отслеживает появление лотов по конкретному адресу в Москве. В текущей схеме он работает как RU device: локально парсит российские источники, сохраняет найденные события в SQLite-очередь и доставляет их на VPS по прямому HTTP API. Telegram-рассылка выполняется только на VPS.

Монитор умеет ловить оба случая:

1. на торги выставлены одна или несколько комнат в квартире;
2. на торги выставлена вся квартира целиком.

## Что проверяется

По умолчанию включены источники:

- `investmoscow` — страницы Инвестпортала Москвы: комнаты, квартиры и общий список торгов;
- `torgi_gov` — публичная Excel-выгрузка ГИС Торги по поисковым запросам;
- `roseltorg` — HTML-fallback по страницам Росэлторга;
- `kp_ugs` — дополнительная городская витрина КП УГС;
- `rosim_fiol` — Росимущество / ФИОЛ;
- `fssp` — извещения ФССП о публичных торгах;
- `fedresurs` — Федресурс / ЕФРСБ, торги по банкротству;
- `sberbank_ast` — Сбербанк-АСТ, банкротство и имущественные торги;
- `mets` — МЭТС, банкротные торги по квартирам/комнатам.

Дополнительно добавлены, но выключены по умолчанию, чтобы не замедлять мониторинг и не увеличивать шум:

- `rts_tender`;
- `rad_lot_online`;
- `domrf`;
- `mosrealstroy`;
- `tbankrot`.

Включить любой из них можно в `config.yaml`, поставив `enabled: true`.

Архитектура сделана через независимые адаптеры источников. Если один сайт меняет разметку, нужно чинить только файл в `auction_monitor/sources/`. Для большинства новых сайтов используется универсальный HTML-адаптер с `urls` и `search_url_templates`.

## Как определяется совпадение

Скрипт не ищет одну точную строку. Он нормализует текст:

- `ул.` → `улица`;
- `д.` → `дом`;
- `к.` / `корп.` → `корпус`;
- `стр.` → `строение`;
- `кв.` → `квартира`;
- `комн.` → `комната`;
- `ё` → `е`.

Дальше считается score:

- совпала улица;
- совпал дом;
- совпал корпус/строение;
- совпал номер квартиры;
- совпали номера комнат;
- объект похож на `комната`, `комнаты`, `доля`, `жилое помещение`;
- объект похож на `квартира` целиком.

Если score выше `min_score_notify`, приходит уведомление.

## Установка без Docker

```bash
cd auction_monitor_project
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
cp .env.example .env
nano config.yaml
nano .env
```

Проверить с выводом поисковых запросов:

```bash
python -m auction_monitor --config config.yaml --show-queries
```

Один цикл RU device:

```bash
python -m auction_monitor --config config.yaml run-once --log-level DEBUG
```

Отправить накопленную очередь:

```bash
python -m auction_monitor --config config.yaml send-pending
```

Принудительный heartbeat, если нет pending-событий:

```bash
python -m auction_monitor --config config.yaml send-heartbeat
```

Получить конфигурацию VPS:

```bash
python -m auction_monitor --config config.yaml fetch-config
```

Постоянный запуск:

```bash
python -m auction_monitor --config config.yaml daemon
```

## Установка через Docker

```bash
cd auction_monitor_project
cp config.example.yaml config.yaml
cp .env.example .env
nano config.yaml
nano .env
mkdir -p data
docker compose up -d --build
```

Логи:

```bash
docker logs -f auction-monitor
```

Остановить:

```bash
docker compose down
```

## Настройка VPS API

RU device использует Bearer-токен из `.env`:

```env
VPS_BASE_URL=http://<VPS_IP>:8080
VPS_DEVICE_TOKEN=replace-with-device-token
VPS_REQUEST_TIMEOUT=20
LOCAL_QUEUE_DB_PATH=data/device_queue.sqlite3
HEARTBEAT_INTERVAL_SECONDS=43200
CONFIG_REFRESH_INTERVAL_SECONDS=3600
BATCH_SIZE=50
```

Домен, HTTPS и reverse proxy для RU device больше не используются. `VPS_BASE_URL` должен указывать прямо на VPS и порт приложения, например `http://203.0.113.10:8080`.

Используются endpoint'ы:

- `GET /health` — проверка доступности VPS перед остальными VPS-запросами;
- `GET /api/v1/device/config`;
- `POST /api/v1/events/batch`;
- `POST /api/v1/device/heartbeat`.

Каждое новое событие сначала попадает в локальную очередь со статусом `pending`. После цикла парсинга устройство сначала отправляет накопленную очередь вместе с новыми событиями через `POST /api/v1/events/batch`. При любой сетевой ошибке события остаются в SQLite и повторно отправляются в следующих циклах.

Если новых и pending-событий нет, устройство отправляет `POST /api/v1/device/heartbeat` не чаще одного раза в 12 часов (`HEARTBEAT_INTERVAL_SECONDS=43200`). Успешная отправка событий также считается heartbeat, поэтому отдельный heartbeat сразу после batch-send не нужен.

## Как добавить ещё один сайт без кода

Если сайт отдаёт обычный HTML и у него есть поиск через GET-параметр, его можно добавить прямо в `config.yaml`:

```yaml
sources:
  my_source:
    enabled: true
    kind: "generic_html"
    source_type: "custom"
    max_pages: 1
    max_details: 30
    urls:
      - "https://example.ru/lots"
    search_url_templates:
      - "https://example.ru/search?q={query}"
```

`{query}` автоматически заменяется на URL-encoded поисковый запрос, сгенерированный из адреса.

## Пример адреса с несколькими комнатами

```yaml
target:
  city: "Москва"
  street: "ул. Красный Казанец"
  house: "13"
  building: ""
  structure: ""
  flat: "198"
  rooms: ["1", "2"]
```

Такой конфиг будет искать:

- квартиру №198 целиком;
- комнату 1;
- комнату 2;
- комнаты 1 и 2 одним лотом;
- жилое помещение/долю по этому адресу, если номера комнат в карточке не указаны.

## Рекомендованные пороги

```yaml
min_score_notify: 45
```

Хороший режим на старте. Будет больше ложных срабатываний, но меньше риск пропустить лот.

```yaml
min_score_notify: 60
```

Строже. Подходит после того, как убедились, что источники хорошо отдают адреса.

## Автозапуск через cron без Docker

Открыть crontab:

```bash
crontab -e
```

Запуск раз в 3 часа:

```cron
0 */3 * * * cd /path/to/auction_monitor_project && .venv/bin/python -m auction_monitor --config config.yaml run-once >> data/monitor.log 2>&1
```

В таком режиме `--loop` не нужен.

## Где хранится история

SQLite-база:

```text
data/auction_monitor.sqlite3
```

Там две таблицы:

- `lots_seen` — все увиденные лоты;
- `notifications` — устаревшая таблица совместимости со старым Telegram-режимом.

Очередь RU device по умолчанию хранится в:

```text
data/device_queue.sqlite3
```

Там лежат `queued_events` и `device_meta` с временем последнего успешного heartbeat, отправки событий и получения конфигурации.

## Ограничения

- HTML-разметка площадок может меняться. Для этого источники вынесены в отдельные адаптеры.
- Инвестпортал может не отдавать все страницы через обычный HTML; основной полный поиск лучше всего делает `torgi_gov` через Excel-выгрузку по адресу.
- Если точный номер комнаты лежит только в PDF-документах к лоту, текущая версия может выдать medium/low-совпадение по адресу и квартире, но не подтвердить номера комнат. Это сделано намеренно: лучше получить предупреждение, чем пропустить лот.

## Быстрая проверка matcher'а

```bash
pip install pytest
pytest -q
```

## Ошибка SSL на `torgi.gov.ru`

Если в логах появилось `SSLCertVerificationError: unable to get local issuer certificate`, это означает, что Python или контейнер не смог найти доверенный корневой сертификат для проверки HTTPS.

Что сделать по порядку:

1. Обновить зависимости проекта:

```bash
pip install -U certifi requests
```

2. Если запуск через Docker, пересобрать образ после обновления проекта:

```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

3. Если используется корпоративный прокси или антивирус с подменой HTTPS-сертификатов, укажите путь к его CA-файлу:

```yaml
sources:
  torgi_gov:
    verify_ssl: true
    ca_bundle: "/path/to/corporate-ca.pem"
```

4. Временный обходной путь, если нужно срочно проверить мониторинг:

```yaml
sources:
  torgi_gov:
    verify_ssl: false
```

Оставлять `verify_ssl: false` постоянно не рекомендуется: это отключает проверку подлинности HTTPS-соединения.
