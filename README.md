# Данные и база Yambda для проекта Скрытые любимчики

Это рабочая часть участника 1. Используем целиком опубликованную выборку `flat/50m/multi_event.parquet`, без дополнительного отбора пользователей и без смешивания с отдельными файлами событий.

## Материалы для жюри

- [Итоговый отчёт](submission/documentation.pdf), [схема БД](submission/schema.pdf), [исследование](submission/research.pdf), [концепция ML](submission/ml.pdf) и [презентация](submission/presentation.pdf).
- [Автономный дашборд](submission/dashboard.html) — скачайте HTML и откройте его в браузере. [Streamlit и инструкция](dashboard/README.md).
- [Методология](analysis/README.md), [проверяемые результаты](analysis/REPORT.md), [проверка трёх KPI на обеих версиях](reports/submission_checks.json).

Основной вопрос: как часто среди регулярных пар «пользователь–трек» у активных слушателей встречаются пары без зарегистрированных реакций и как часто к ним возвращаются за следующую неделю? На отсечении 293 доля таких пар составляет 40 831 / 83 060 (49,16%), возврат — 20 845 / 40 831 (51,05%).

## Запуск

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/download_yambda.py
.venv/bin/python scripts/build_database.py
.venv/bin/python scripts/audit_database.py
.venv/bin/python scripts/write_handoff.py
```

Загрузчик фиксирует ревизию Hugging Face и проверяет размер и SHA256 по официальной записи файла. При повторном запуске использует сохранённую ревизию. Сборщик сохраняет исходные поля, создаёт физические таблицы и отчёт проверок. Уже существующая БД защищена от перезаписи: для нового прогона сначала выберите новое имя файла в сборщике или сохраните прежнюю БД отдельно.

Результаты: `data/manifest.json`, `data/yambda.duckdb`, `reports/data_quality.json`, `sql/schema.sql`. Наличие файла БД после прерванного запуска само по себе не означает успешную сборку; успешный запуск завершается проверками баланса и обновлённым отчётом с `run_id`.

Используйте Python 3.13 (проверенное окружение). Если есть готовый файл `yambda.duckdb`, поместите его в `data/` и пропустите загрузку и сборку. Для нового прогона сначала уберите готовую БД из `data/` в другое место.

## Пересчёт и проверка

```sh
.venv/bin/python -m pip install -r analysis/requirements.txt
.venv/bin/python analysis/check_edges.py
.venv/bin/python analysis/run.py
.venv/bin/python analysis/publish.py
cp analysis/results/*.csv dashboard/data/
cp analysis/results/provenance.json reports/data_quality.json dashboard/data/
.venv/bin/python analysis/verify_submission.py
.venv/bin/python dashboard/export_html.py submission/dashboard.html
```

Проверка читает DuckDB без записи, сравнивает независимый SQL для трёх KPI на днях 293 и 286, проверяет контрольные группы и сверяет данные дашборда с CSV. `source_run_id` относится к фактической загрузке БД. Версия аналитической конфигурации и границы хранятся в `analysis/contract.json`.

## Словарь полей

| Поле | Смысл | Правило |
| --- | --- | --- |
| uid | Анонимизированный пользователь | Не интерпретировать как демографию |
| item_id | Идентификатор трека | Не содержит названия или жанра |
| timestamp | Относительные секунды | См. контракт времени |
| is_organic | Источник события | 1 — органический, 0 — рекомендательный |
| event_type | Вид действия | listen, like, unlike, dislike, undislike |
| played_ratio_pct | Доля проигрывания в процентах | Nullable у реакций; 0 и >100 в данных допустимы |
| track_length_seconds | Длительность трека в секундах | Nullable у реакций |
| event_id | Номер исходной строки | Добавлен проектом, не идентификатор действия |
| source_file | Путь исходного файла в репозитории HF | Добавлен проектом |
| t_seconds | Копия timestamp в BIGINT | Добавлена проектом для безопасных разностей |
| is_qualified | listen с долей >50 | Добавлен проектом; false для реакций |

## Хранение

`events_raw` содержит все исходные строки, технический `event_id` с нулевой нумерацией строки Parquet и `source_file`. Совпадения исходных событий сохраняются. `events_clean` содержит строки, прошедшие структурные проверки, и производные `t_seconds` и `is_qualified`. `events_quarantine` содержит строки с нарушением контракта. `users` и `items` — справочники наблюдаемых идентификаторов. `run_manifest` связывает загрузку с источником.

`uid,item_id,timestamp` не уникальны. `event_id` отражает положение строки в конкретном файле конкретной ревизии, а не идентификатор действия в сервисе. Ключи справочников заданы в БД; внешние связи проверяются запросом и показаны на схеме. Для большого журнала ключ event_id логический, без отдельного индекса; уникальность следует из нумерации исходных строк. Физических внешних ключей у событий нет, чтобы не усложнять загрузку большого журнала.

Нулевые длительности и отсутствующие параметры у listen исключаются из чистого слоя. Nullable-параметры у реакций ожидаемы; заполненные параметры у реакций направляются в карантин. Доли выше 100 сохраняются. Граница квалифицированного прослушивания — строго больше 50%. Причины и количества нарушений следует читать совместно с исходным слоем и отчётом.

## Схема

```mermaid
erDiagram
    users ||--o{ events_clean : uid
    items ||--o{ events_clean : item_id
    events_raw ||--o| events_clean : event_id
    events_raw ||--o| events_quarantine : event_id
    users {
        uint32 uid PK
    }
    items {
        uint32 item_id PK
    }
    events_clean {
        bigint event_id "логический ключ"
        uint32 uid FK
        uint32 item_id FK
        uint32 timestamp
        uint8 is_organic
        string event_type
        uint16 played_ratio_pct
        uint32 track_length_seconds
        bigint t_seconds
        boolean is_qualified
    }
```

Поля и физические типы сверяются с `schema_arrow` в отчёте; обозначения FK на диаграмме показывают логические связи. Таблицы `pair_features` и исследовательские метрики создаёт участник 2, они не входят в исходную схему Yambda.

## Получение данных для исследования

```python
import duckdb
connection = duckdb.connect('data/yambda.duckdb', read_only=True)
print(connection.sql('SELECT * FROM run_manifest').fetchall())
print(connection.sql('SELECT event_type, count(*) FROM events_clean GROUP BY event_type').fetchall())
```

Участнику 2 передаём БД, manifest, отчёт, `docs/time_contract.md` и схему. Все реакции доступны по полной истории выбранной выборки. Начальное состояние лайков до начала наблюдения неизвестно. Временные окна исследователь обязан вычислять по одному согласованному cutoff, не используя будущие события при отборе.

## Источники

- [Карточка Yambda](https://huggingface.co/datasets/yandex/yambda).
- [Официальные константы времени](https://huggingface.co/datasets/yandex/yambda/blob/4dcfdd370180347ac75f6ece07d76cac196e3da4/benchmarks/yambda/constants.py).
- [Официальное разбиение по времени](https://huggingface.co/datasets/yandex/yambda/blob/4dcfdd370180347ac75f6ece07d76cac196e3da4/benchmarks/yambda/processing/timesplit.py).
