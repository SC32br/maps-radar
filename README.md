# Maps Radar

Стол фирм с карт 2GIS, Яндекс.Карт и Google Maps. Город + поисковые слова, результат в базу, человек звонит из карточки.

Клиентские ключи и живая база сюда не входят; здесь скелет FastAPI / SQLite / Jinja.

GitHub Pages этот сервис не поднимет. Это FastAPI, ему нужен процесс Python.

## Что делает

Собирает фирмы по городу и ключевым словам с трёх карт. Показывает в дашборде: название, адрес, телефон, сайт, рейтинг. Человек ставит статус: новая, смотрю, беру, не то, готово. CSV на выгрузку.

ИНН на картах нет. Для сопоставления по ИНН есть заглушка под DaData (матч по названию + адресу).

## Три провайдера, ноль API-ключей

Сбор идёт без ключей карт.

- **2GIS**: Playwright, системный Chrome (`channel="chrome"`). Парсит initialState JSON со страницы. Телефоны, сайт, email в contact_groups на странице фирмы, в поисковой выдаче их нет.
- **Яндекс.Карты**: HTTP без браузера. Парсит встроенный JSON из HTML поиска (requestQuery + items). Если Яндекс сменит структуру, коллектор перестанет работать.
- **Google Maps**: Playwright, системный Chrome. Запрос tbm=map, парсинг вложенных массивов. С датацентровых IP может быть пусто, это нормально.

Коллекторы 2GIS и Google требуют установленный Google Chrome. Без Chrome они пропускаются, дашборд работает на seed-данных.

## Запуск

Python 3.11+.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Install Google Chrome (stable) on the machine. Playwright driver is enough, do not install bundled Chromium for collect.

В `.env` задайте `DASHBOARD_PASSWORD` и `SESSION_SECRET` (`openssl rand -hex 32`). Логин по умолчанию `admin`, хост `localhost`.

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Откройте http://127.0.0.1:8000. Первый старт кладёт в SQLite демо-фирмы: ООО «Пример Гео» и ещё несколько. Телефоны и домены вымышленные.

Сбор с карт:

```bash
python -m app.collect
```

Обогащение сайтов (email, соцсети):

```bash
python -m app.enrich
```

Сбор 2GIS и Google по умолчанию в headed-режиме. Для headless установите в config.yaml:

```yaml
browser:
  headless: true
  channel: chrome
```

Linux без GUI требует виртуальный дисплей (Xvfb) для headed-режима.

## Переменные окружения

Имена в `.env.example`. Секреты в git не класть.

- `SITE_HOST`, `APP_BIND`, `APP_PORT`
- `DASHBOARD_LOGIN`, `DASHBOARD_PASSWORD`
- `SESSION_SECRET`
- `DATA_DIR`

API-ключей карт нет.

## config.yaml

Город, центр, запросы, провайдеры, браузер.

```yaml
city: Брянск
lat: 53.2434
lon: 34.3640
zoom: 13

queries:
  - геодезия
  - фундамент
  - сваи

providers:
  - 2gis
  - yandex
  - google

browser:
  headless: false
  channel: chrome
  window_size: "1920,1080"

collect:
  max_pages: 5
  max_cards: 200
```

## Тесты

```bash
pytest tests/
```

Проверяют: парсинг initialState 2GIS, извлечение contact_groups, парсинг Yandex JSON, парсинг Google tbm=map, фильтрацию email от false positive. Playwright не запускается в тестах.

## Для агентов

Краткий индекс: [llms.txt](llms.txt). Пакет Python: `app`. База: `data/maps.db` (в git не входит). Демо-фирмы создаёт `app/seed.py` при пустой таблице.

## Лицензия

MIT. Copyright (c) Сергей Ноздров.
