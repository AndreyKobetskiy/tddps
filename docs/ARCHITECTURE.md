# Архитектура проекта

Проект состоит из генератора синтетической телеметрии, детектора аномалий и двух способов просмотра результатов: автономного отчёта и потокового MQTT-демо.

## Размещение компонентов

Все пути к файлам в тексте отсчитываются от корня проекта.
Python загружает модули из пакетов `src` и `scripts`.
Шаблоны лежат в `src/dashboard/templates/`, стили и скрипты — в
`src/dashboard/static/`. Адреса в браузере сохраняются.
Генератор конфигурации Grafana запускается через `make dashboard`.
Grafana загружает [telemetry.json](../config/grafana/provisioning/dashboards/telemetry.json)
и [incidents.json](../config/grafana/provisioning/dashboards/incidents.json).
Docker Compose подключает [provisioning](../config/grafana/provisioning)
и [mosquitto.conf](../config/mosquitto/mosquitto.conf) только для чтения.

## Слои

```mermaid
flowchart LR
  GEN["src/simulation/generate.py / src/simulation/telemetry_modes.py"] --> CSV["CSV датасет"]
  CSV --> LOAD["src.dashboard.data"]
  LOAD --> DET["src/detection/detect.py / src/simulation/telemetry_modes.py"]
  LOAD --> OFF["Автономный отчёт"]
  OFF --> HTML["HTML, CSS и JS"]
  LOAD --> FRAMES["src.transport.stream"]
  FRAMES --> PUB["scripts/mqtt_publish.py · CSV replay"]
  SCHED["src/simulation/schedule.py и src/simulation/accidents.py"] --> SIM["src/simulation/simulator.py"]
  SIM --> DETECT["src/detection/detection.py и src/detection/process_rules.py"]
  DETECT --> CLASS["src/detection/diagnosis.py"]
  SIM --> SIMPUB["scripts/mqtt_simulate.py"]
  DETECT --> SIMPUB
  CLASS --> SIMPUB
  SIMPUB --> MQTT["Mosquitto"]
  PUB --> MQTT
  MQTT --> GF["Grafana · telemetry/+/+"]
  MQTT --> ARCHIVE["scripts.archive_telemetry · dashboard/+/+"]
  ARCHIVE --> DB["PostgreSQL"]
  DB --> INCIDENTS["Grafana · Аварии оборудования"]
  MQTT --> BRIDGE["src.transport.mqtt"]
  BRIDGE --> API["src.dashboard.live · FastAPI/SSE"]
  API --> LIVE["live.html / live.js"]
```

| Слой | Ответственность |
|---|---|
| Генерация и детекция | Создание CSV, эталонных значений, наблюдений и аномалий |
| Подготовка данных | `src.dashboard.data` связывает CSV, собирает ряды и события |
| Потоковая модель | `src.transport.stream` преобразует подготовленный набор в кадры по времени |
| Симуляция | `src.simulation.simulator` генерирует новые значения из моделей оборудования, шума и разметки аномалий |
| Транспорт | `scripts/mqtt_publish.py` публикует кадры CSV; `scripts/mqtt_simulate.py` публикует онлайн-симуляцию; `src.transport.mqtt` принимает MQTT и раздаёт подписчикам |
| Представление | Офлайн: `index.html`, `dashboard.js`, `charts.js`, `ui.js`, `dashboard.css`; live: `live.html`, `live.js` |
| HTTP/API | `src.dashboard.live` раздаёт страницу и каталог, проверяет SSE-подписки и связывает браузер с MQTT |
| Сборка отчётов | `src/dashboard/report.py` создаёт автономный HTML; `src/dashboard/batches.py` собирает пакетные отчёты |

## Офлайн-отчёт

Запуск: `python -m scripts.visualize <датасет> --output <папка>`. Python читает CSV и встраивает данные, стили и сценарии в переносимый `index.html`. Для просмотра не нужны сервер и интернет.

## Потоковое демо

Запуск и остановка описаны в [README.md](../README.md). Флаг `--simulate` на сервере выбирает каталог без CSV. Значения генерирует отдельный процесс `scripts/mqtt_simulate.py`; альтернативный режим публикует кадры CSV. Оба издателя через `src.transport.contract.publish_frame` отправляют два сообщения QoS 1 на каждый кадр.

- Grafana читает `telemetry/<machine_id>/<field>`. Плоский JSON содержит `time`, `ref`, непустые `obs_<id>` и при наличии событий `anomaly_<id>` со значением аномального измерения соответствующего наблюдателя.
- WebDashboard читает `dashboard/<machine_id>/<field>`. JSON содержит `machine_id`, `field` и полный `point` с полями `t`, `ref`, `readings`, `events`. Необязательные поля включают `predictions`, `diagnosis`, `incident` и `twin`. При переполнении очереди подробной подписки мост сохраняет последние 256 сообщений.

Публикации независимы. Для сопоставления используйте идентификатор машины, поле и время в миллисекундах (`time` и `t`). Издатели и мост нужно обновлять вместе.

### SQL-архив

Контейнер `archive` подписывается на полные кадры `dashboard/+/+`. В `telemetry`
хранятся поле, оборудование, модельная метка, время приёма и полный `point` в
JSONB. Издатели записывают в `point.run_id` UUID запуска, поэтому прогоны с
одинаковыми модельными метками остаются различимы. Кадры старых издателей
попадают в один общий запуск с нулевым UUID.

`equipment_incidents` хранит одну строку на аварию по UUID запуска, объекту и
модельному времени начала. Повторные кадры обновляют последнюю наблюдавшуюся
фазу, а результат классификатора добавляется при первом диагнозе. Grafana
выбирает период по времени первого полученного сообщения и читает таблицу
через отдельную роль с правом `SELECT`.

Архиватор подтверждает кадры MQTT QoS 1 после коммита обеих таблиц. Первичные
ключи делают повторную доставку идемпотентной. У брокера есть постоянная сессия
архиватора с конечной очередью. Схема и SQL-роли создаются при первичной
инициализации тома PostgreSQL. Параметры и команды для проверки приведены в
[README.md](../README.md#ручная-проверка-архива-аварий).

### Контракт WebDashboard

| HTTP GET | Формат и назначение |
|---|---|
| `/api/catalog` | JSON со списком объектов, типами и полями |
| `/api/overview` | SSE со сводкой по ID каждые 250 мс. Поля записи — `fields` и `diagnosis` |
| `/api/stream?machine_id=1` | SSE выбранного объекта. Каждое сообщение содержит `field` и `point` |
| `/api/stream?machine_id=1&field=current_a` | SSE одного параметра. Каждое сообщение содержит сам объект `point` |

[MQTTStream](../src/transport/mqtt.py) собирает по каждому объекту
полный набор полей каталога с одной меткой `t`. Незавершённый набор
заменяется при смене метки. Через четыре секунды без полного обновления
объект исчезает из сводки, а браузер показывает серую карточку.
Для сигнала используются `point.predictions` и события с `pred=true`.
Диагноз имеет приоритет над сигналом. Поля `incident` и `events[].label`
не определяют статус карточки. В Grafana маркеры `anomaly_*` берутся
из `events`. Отдельные потоковые `predictions` и `diagnosis` туда не передаются.

[live.js](../src/dashboard/static/live.js) держит подписку обзора открытой
при переключении подробного потока. [equipment.js](../src/dashboard/static/equipment.js)
связывает 52 параметра с SVG-маркерами по имени поля. История графика
и статистики хранится в браузере и очищается при смене объекта.

Демо использует один локальный брокер без аутентификации. Онлайн-симуляция создаёт новые данные по моделям проекта, но не подключается к датчикам. Это учебная схема и не интерфейс управления оборудованием.

## Служебные и генерируемые файлы

Python-кеши `__pycache__` и `*.pyc` исключены через `.gitignore`. Каталоги датасетов и готовых отчётов могут содержать пользовательские результаты; их не следует удалять при очистке исходников.

## Двойник токарного станка

Оба источника кадров вызывают `src.detection.twin.attach_current_twin` до публикации. Для `lathe/current_a` в `point.twin` передаются медиана `load_pct`, модельный ток `current_a` и словарь `residuals_a` (измерение минус модель по ID наблюдателя). Эталон и события в расчёте не участвуют. При отсутствии нагрузки за текущую метку времени блок пропускается, при отсутствии тока прогноз сохраняется с пустым словарём отклонений. Плоское сообщение Grafana получает только дополнительный ряд `twin_current_a`. Темы и частота сообщений остаются прежними.
