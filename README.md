# Event Processor

Микросервис для приёма S2S-событий о кликах и покупках с последующей обогащённой отправкой данных в AdVantage.

Решение тестового задания на позицию Junior Python Developer.

## Оглавление

- [Описание](#описание)
- [Архитектура](#архитектура)
- [Стек технологий](#стек-технологий)
- [Быстрый старт](#быстрый-старт)
- [API](#api)
- [Бизнес-логика](#бизнес-логика)
- [Тестирование](#тестирование)
- [Конфигурация](#конфигурация)
- [Допущения](#допущения)
- [Структура проекта](#структура-проекта)

## Описание

Микросервис принимает события от двух источников:

- ADs Service — события о кликах пользователей по рекламе.
- Payment Service — события о покупках пользователей.

Сервис обогащает данные покупки информацией о клике и надёжно доставляет их во внешнюю систему AdVantage.

Ключевые требования из ТЗ:

- клики уникализируются по `clid`;
- покупки уникализируются по паре `clid + ts`;
- каждая новая покупка должна быть отправлена в AdVantage;
- данные могут приходить с задержкой;
- критически важно добиться окончательной передачи данных в AdVantage.

## Архитектура

```text
ADs Service
    |
    | POST /events/click
    v
Event Processor API  ----------------+
    ^                                |
    | POST /events/payment           |
    |                                v
Payment Service                  PostgreSQL
                                 - clicks
                                 - payments
                                 - outbox
                                     |
                                     v
                              Outbox Worker
                                     |
                                     | HTTP POST /api/v3/click/
                                     v
                                AdVantage API
```

Для локальной разработки и проверки вместо реального AdVantage используется Mock AdVantage.

## Стек технологий

- Python 3.12
- FastAPI
- SQLAlchemy 2.0
- Pydantic v2
- PostgreSQL 16
- httpx
- pytest
- Docker
- Docker Compose
- Git

## Быстрый старт

### Требования

- Docker Desktop
- Docker Compose
- Git

### Запуск

```bash
docker compose up --build -d
```

Проверить статус контейнеров:

```bash
docker compose ps
```

Ожидаемые сервисы:

- db
- api
- worker
- mock-advantage

### Полезные адреса

| Сервис | URL |
|---|---|
| API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| Mock AdVantage | http://localhost:9000 |
| PostgreSQL | localhost:5432 |

### Проверка здоровья API

```bash
curl http://localhost:8000/health
```

Ожидаемый ответ:

```json
{
  "status": "ok"
}
```

### Остановка

```bash
docker compose down
```

Полный сброс с удалением volume PostgreSQL:

```bash
docker compose down -v
```

## API

### Приём клика

```http
POST /events/click
Content-Type: application/json
```

Пример тела запроса:

```json
{
  "clid": "click-123",
  "ad id": 456,
  "click spend": 10.5,
  "ts": "2026-08-13T12:00:00Z"
}
```

Ответ:

```json
{
  "status": "accepted"
}
```

### Приём покупки

```http
POST /events/payment
Content-Type: application/json
```

Пример тела запроса:

```json
{
  "clid": "click-123",
  "payout": 100.0,
  "ts": "2026-08-13T12:05:00Z"
}
```

Ответ:

```json
{
  "status": "accepted"
}
```

### Ошибки валидации

Если обязательное поле отсутствует или имеет некорректный формат, API вернёт HTTP 422.

## Бизнес-логика

### Дедупликация кликов

Клики могут повторяться с одним и тем же `clid`.

Правило:

```text
Повторный клик с тем же clid считается артефактом и игнорируется.
```

Уникальность клика:

```text
clid
```

### Дедупликация покупок

Покупки могут повторяться.

Правило:

```text
Покупка уникальна по паре clid + ts.
```

Если приходит покупка с тем же `clid`, но другим `ts`, она считается новой и должна быть отправлена в AdVantage.

### Обработка задержек данных

Сервис корректно обрабатывает кейс, когда события приходят не по порядку.

#### Сценарий 1: сначала клик, потом покупка

```text
1. Приходит клик.
2. Приходит покупка.
3. Покупка связывается с кликом.
4. Создаётся outbox-запись.
5. Worker отправляет данные в AdVantage.
```

#### Сценарий 2: сначала покупка, потом клик

```text
1. Приходит покупка.
2. Клик ещё не пришёл.
3. Покупка сохраняется и ждёт клик.
4. Приходит клик.
5. Покупка связывается с кликом.
6. Создаётся outbox-запись.
7. Worker отправляет данные в AdVantage.
```

### Гарантированная доставка

Для надёжной доставки используется паттерн Outbox.

```text
payment + click -> outbox -> worker -> AdVantage
```

Правила отправки:

- данные ставятся в таблицу `outbox`;
- фоновый worker забирает записи из `outbox`;
- успешной считается только HTTP 200 от AdVantage;
- любой другой статус или сетевая ошибка считаются ошибкой;
- при ошибке worker повторяет отправку с exponential backoff.

Пример retry:

```text
1 ошибка -> повтор через 2 секунды
2 ошибка -> повтор через 4 секунды
3 ошибка -> повтор через 8 секунд
4 ошибка -> повтор через 16 секунд
...
максимальная задержка ограничена конфигурацией
```

## Тестирование

### Запуск тестов в Docker

```bash
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit
```

### Локальный запуск тестов

Создать виртуальное окружение:

```bash
python -m venv .venv
```

Активировать в PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Установить зависимости:

```bash
pip install -r requirements.txt
```

Запустить тесты:

```bash
pytest -v
```

### Что покрыто тестами

- приём кликов;
- приём покупок;
- дедупликация кликов по `clid`;
- дедупликация покупок по `clid + ts`;
- новая покупка с тем же `clid`, но другим `ts`;
- сценарий "покупка пришла раньше клика";
- сценарий "клик пришёл раньше покупки";
- несколько покупок на один клик;
- создание outbox-записей;
- HTTP-клиент AdVantage;
- обработка HTTP 200;
- обработка не-200 статусов;
- обработка сетевых ошибок;
- exponential backoff;
- логика outbox worker.

## Конфигурация

Переменные окружения:

| Переменная | По умолчанию | Описание |
|---|---:|---|
| DATABASE_URL | postgresql+psycopg2://postgres:postgres@localhost:5432/event_processor | Подключение к PostgreSQL |
| ADVANTAGE_BASE_URL | https://my.advantage.com | Базовый URL AdVantage |
| ADVANTAGE_TOKEN | test-token | Bearer token для AdVantage |
| ADVANTAGE_CLICK_PATH | /api/v3/click/ | Путь эндпоинта AdVantage |
| PAYOUT_CURRENCY | USD | Валюта payout |
| CLICK_SPEND_CURRENCY | USD | Валюта click spend |
| OUTBOX_WORKER_INTERVAL_SECONDS | 1 | Интервал опроса outbox |
| OUTBOX_BATCH_SIZE | 100 | Количество записей за один проход worker'а |
| OUTBOX_PROCESSING_TIMEOUT_MINUTES | 5 | Таймаут для зависших processing-записей |
| OUTBOX_MAX_RETRY_DELAY_SECONDS | 3600 | Максимальная задержка retry |
| HTTP_TIMEOUT_SECONDS | 10 | Таймаут HTTP-клиента |

Пример `.env.example` уже находится в корне проекта.

Для локального запуска вне Docker можно создать:

```bash
cp .env.example .env
```

## Допущения

### 1. Валюты не приходят в событиях

В событиях от ADs Service и Payment Service нет информации о валютах.

Но AdVantage требует поля:

```json
{
  "payout currency": "USD",
  "click spend currency": "USD"
}
```

Поэтому значения валют берутся из конфигурации:

```env
PAYOUT_CURRENCY=USD
CLICK_SPEND_CURRENCY=USD
```

### 2. Успешной считается только HTTP 200

Согласно ТЗ:

```text
Любой HTTP-статус, отличный от 200, означает, что данные не были переданы.
```

Поэтому клиент AdVantage считает успешной только ответ с кодом 200.

### 3. Endpoint AdVantage конфигурируется

В ТЗ указано, что endpoint AdVantage может меняться и не работает.

Поэтому:

```env
ADVANTAGE_BASE_URL
ADVANTAGE_TOKEN
ADVANTAGE_CLICK_PATH
```

вынесены в конфигурацию.

Для локальной проверки используется Mock AdVantage:

```text
http://localhost:9000
```

## Структура проекта

```text
event-processor/
├── app/
│   ├── clients/
│   │   ├── __init__.py
│   │   └── advantage_client.py
│   ├── services/
│   │   ├── __init__.py
│   │   └── event_service.py
│   ├── workers/
│   │   ├── __init__.py
│   │   └── outbox_worker.py
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   └── utils.py
├── mock_advantage/
│   ├── __init__.py
│   └── main.py
├── scripts/
│   └── send_test_events.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_advantage_client.py
│   ├── test_api.py
│   ├── test_event_service.py
│   └── test_outbox_worker.py
├── .dockerignore
├── .env.example
├── .gitignore
├── docker-compose.test.yml
├── docker-compose.yml
├── Dockerfile
├── pytest.ini
├── README.md
└── requirements.txt
```