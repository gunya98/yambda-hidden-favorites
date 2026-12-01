import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
quality = json.loads((root / 'reports/data_quality.json').read_text())
manifest = json.loads((root / 'data/manifest.json').read_text())
counts = quality['counts']
ranges = quality['ranges']
duration = (ranges['max_timestamp'] - ranges['min_timestamp']) / 86400
events = '\n'.join(f"| {entry['event_type']} | {entry['rows']:,} | {entry['min_timestamp']} | {entry['max_timestamp']} |" for entry in quality['events'])
schema = '\n'.join(f'| {name} | {dtype} |' for name, dtype in quality['schema_arrow'].items())
content = f'''# Передача данных участнику 2

Загрузка завершена. Run ID: `{quality['run_id']}`. Используется вся опубликованная выборка flat/50m, без дополнительного отбора. Исследовательские метрики ещё не рассчитаны.

## Файлы

- База: `data/yambda.duckdb`.
- Ревизия Yambda: `{manifest['revision']}`.
- Исходник: `{manifest['path']}`, {manifest['bytes']:,} байт.
- SHA256: `{manifest['sha256']}`; совпадает с опубликованной контрольной суммой.
- Отчёт проверок: `reports/data_quality.json`.
- Структура БД: `sql/schema.sql`; схема связей и инструкция — `README.md`.
- Единицы времени и границы — `docs/time_contract.md`.

## Фактический объём

Исходных событий: {counts['raw']:,}. Чистых: {counts['clean']:,}. Карантин: {counts['quarantine']:,}. Пользователей в чистом слое: {counts['users']:,}; треков: {counts['items']:,}.

| Событие | Строк | Минимум timestamp | Максимум timestamp |
| --- | ---: | ---: | ---: |
{events}

Количество строк исходного файла сверено с метаданными Parquet. Баланс raw = clean + quarantine соблюдён. Событий без записи в справочниках: {quality['referential_integrity']['orphan_events']:,}.

## Фактическая схема исходника

| Поле | Тип Arrow |
| --- | --- |
{schema}

Nullable-параметры прослушивания у реакций ожидаемы. Смысл одной строки — зарегистрированное событие одной пары пользователь–трек. event_id в БД — техническая нумерация исходных строк, не поле Yambda.

## Время и качество

timestamp: от {ranges['min_timestamp']} до {ranges['max_timestamp']}; размах {duration:.3f} относительных суток. Строк с timestamp, не кратным 5: {ranges['not_multiple_of_five']:,}. На основании официального кода benchmark используем секунды без умножения на 5. Календарное начало неизвестно. Для выбора окон обязательно посмотрите daily в JSON: размах между крайними событиями не доказывает непрерывную полноту логирования.

Минимальная и максимальная доля прослушивания: {ranges['min_ratio']} и {ranges['max_ratio']}%. Значений >100%: {ranges['ratio_above_100']:,}; они сохранены. Прослушиваний ровно 50%: {ranges['ratio_exactly_50']:,}; они не входят в is_qualified. Нулевых длительностей: {ranges['zero_duration']:,}.

Групп полностью одинаковых исходных строк: {quality['duplicates']['duplicate_groups']:,}; дополнительных строк в этих группах: {quality['duplicates']['extra_rows']:,}. В основном слое они сохранены. Одинаковые поля при квантованном времени не обязательно означают техническое дублирование.

Групп пара–время с противоположными реакциями: {quality['ambiguous_reactions']['pair_time_groups']:,}. Их порядок по event_id не устанавливать. Пропуски по полям, источники взаимодействия, дневная плотность и причины карантина представлены в JSON. Суммы причин могут пересекаться.

## Следующий шаг участника 2

Подключиться read_only, проверить run_manifest и выбрать общий cutoff с покрытием последних 28 суток истории и 7 суток будущего. Реакции для кандидата проверять по всей доступной истории до cutoff. Использовать is_qualified только для listen. Отсутствие событий до начала наблюдения не восстанавливает прежнее состояние лайков. Источник is_organic не является показом рекомендации или доказательством самостоятельного намерения.

После расчёта передать участнику 1 три KPI вместе с SQL, числителями, знаменателями и config_version для независимой сверки. Эта сверка ещё не выполнена: расчётов участника 2 пока нет.
'''
(root / 'HANDOFF.md').write_text(content)
print('Created HANDOFF.md')
