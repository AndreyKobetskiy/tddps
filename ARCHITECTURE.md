# Архитектура проекта

Проект состоит из генератора синтетической телеметрии, детектора аномалий и двух способов просмотра результатов: автономного отчёта и потокового MQTT-демо.

## Слои

```mermaid
flowchart LR
  GEN["generate.py / telemetry_modes.py"] --> CSV["CSV датасет"]
  CSV --> LOAD["telemetry_dashboard.data"]
  LOAD --> DET["detect.py / telemetry_modes.py"]
  LOAD --> OFF["Автономный отчёт"]
  OFF --> HTML["HTML, CSS и JS"]
  LOAD --> FRAMES["telemetry_dashboard.stream"]
  FRAMES --> PUB["mqtt_publish.py · CSV replay"]
  SIM["telemetry_dashboard.simulator · online values"] --> SIMPUB["mqtt_simulate.py"]
  SIMPUB --> MQTT["Mosquitto"]
  PUB --> MQTT
  MQTT --> BRIDGE["telemetry_dashboard.mqtt"]
  BRIDGE --> API["telemetry_dashboard.live · FastAPI/SSE"]
  API --> LIVE["live.html / live.js"]
```

| Слой | Ответственность |
|---|---|
| Генерация и детекция | Создание CSV, эталонных значений, наблюдений и аномалий |
| Подготовка данных | `telemetry_dashboard.data` связывает CSV, собирает ряды и события |
| Потоковая модель | `telemetry_dashboard.stream` преобразует подготовленный набор в кадры по времени |
| Симуляция | `telemetry_dashboard.simulator` генерирует новые значения из моделей оборудования, шума и разметки аномалий |
| Транспорт | `mqtt_publish.py` публикует кадры CSV; `mqtt_simulate.py` публикует онлайн-симуляцию; `telemetry_dashboard.mqtt` принимает MQTT и раздаёт подписчикам |
| Представление | Офлайн: `index.html`, `dashboard.js`, `charts.js`, `ui.js`, `dashboard.css`; live: `live.html`, `live.js` |
| HTTP/API | `telemetry_dashboard.live` раздаёт страницу и каталог, проверяет SSE-подписки и связывает браузер с MQTT |
| Сборка отчётов | `report.py` создаёт автономный HTML; `batches.py` собирает пакетные отчёты |

## Офлайн-отчёт

Запуск: `python visualize.py <датасет> --output <папка>`. Python читает CSV и встраивает данные, стили и сценарии в переносимый `index.html`. Для просмотра не нужны сервер и интернет.

## Потоковое демо

Запуск и остановка описаны в [README.md](README.md). Режим `--simulate` генерирует новые значения без файлов; альтернативный режим публикует кадры CSV. Источники передают сообщения в топики `telemetry/<machine_id>/<field>`, FastAPI получает их от Mosquitto и передаёт подключённым страницам по SSE. Транспорт отделён от генерации, поэтому позже симулятор можно заменить адаптером реальных данных.

Демо использует один локальный брокер без аутентификации. Онлайн-симуляция создаёт новые данные по моделям проекта, но не подключается к датчикам. Это учебная схема и не интерфейс управления оборудованием.

## Служебные и генерируемые файлы

Python-кеши `__pycache__` и `*.pyc` исключены через `.gitignore`. Каталоги датасетов и готовых отчётов могут содержать пользовательские результаты; их не следует удалять при очистке исходников.
