# Дашборд «Скрытые любимчики»

Для аналитика музыкального сервиса и жюри. Дашборд показывает масштаб повторного прослушивания без реакций, сравнивает возврат за неделю и разбивает регулярные пары по выбранному срезу. Дни 293 и 286 переключают заранее рассчитанные таблицы одной версии. Числитель и знаменатель относятся к одному отсечению.

- **Без установки.** Скачайте `submission/dashboard.html` и откройте в браузере с JavaScript. Файл работает без сети.
- **Streamlit.** Из корня репозитория запустите команды ниже. Для просмотра не требуются DuckDB и исходный Parquet.

```sh
python3 -m venv .venv-dashboard
.venv-dashboard/bin/python -m pip install -r dashboard/requirements.txt
.venv-dashboard/bin/python -m streamlit run dashboard/app.py
```

Для обновления перенесите CSV и provenance из `analysis/results/` и отчёт качества из `reports/` согласно основному README. Основные показатели сверяются для обоих отсечений командой `python analysis/verify_submission.py`.
