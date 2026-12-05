# Дашборд «Скрытые любимчики» (участник 3)

Источник: ветка `analysis/hidden-favorites`, коммит a352e46. Файлы `analysis/results/*.csv` и `reports/data_quality.json` скопированы в `data/`.

Запуск: `pip install -r requirements.txt`, затем `streamlit run app.py`. Исходные данные и DuckDB не нужны.

Фильтры: версия расчёта (день отсечения 293 или 286) и выбор среза на вкладке 4. Оба переключают готовые таблицы, пересчёта на лету нет.
Обновить данные: заменить CSV в `data/` и перезапустить.

Сверка перед сдачей с `analysis/REPORT.md`: hidden_rate 40 831 / 83 060 (49,16%), user_reach 2 886 / 6 509, hidden_q_share 347 312 / 3 573 843.
