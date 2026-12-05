"""Скрытые любимчики — дашборд на результатах участника 2 (ветка analysis/hidden-favorites).
Запуск: pip install -r requirements.txt && streamlit run app.py
Все числа читаются из data/*.csv; ничего не пересчитывается."""
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
from math import isfinite
import streamlit as st

D = Path(__file__).parent / "data"
st.set_page_config(page_title="Скрытые любимчики", layout="wide")


@st.cache_data
def csv(n):
    return pd.read_csv(D / f"{n}.csv")


prov = json.loads((D / "provenance.json").read_text(encoding="utf-8"))
dq = json.loads((D / "data_quality.json").read_text(encoding="utf-8"))
cut = st.sidebar.radio("Версия расчёта (день отсечения)", [prov["primary_cutoff_day"], prov["replication_cutoff_day"]],
                       format_func=lambda c: f"{c} · основной" if c == prov["primary_cutoff_day"] else f"{c} · повторная проверка")
st.sidebar.caption("Переключает заранее рассчитанные таблицы. Сами числа не пересчитываются.")


def V(n):
    d = csv(n)
    return d[(d.cutoff_day == cut) & (d.config_version == prov["config_version"])]


def pct(x):
    return f"{x * 100:.2f}%".replace(".", ",") if isfinite(x) else "нет данных"


def frac(n, d):
    return f"{int(n):,} / {int(d):,}".replace(",", " ")


names = {"hidden": "Скрытые S", "liked": "Регулярные с лайком", "repeat": "2–4 Q без реакций", "single": "Один Q"}

st.title("Скрытые любимчики")
st.caption("Для аналитика музыкального сервиса и жюри. Выберите день отсечения, сравните возврат и проверьте числители и знаменатели.")
st.caption("Регулярно прослушиваемые пары «пользователь–трек» без зарегистрированного лайка. "
           "Это поведенческий признак: он не доказывает симпатию и причины отсутствия лайка.")
t1, t2, t3, t4, t5 = st.tabs(["1 · Обзор", "2 · Кто такие скрытые", "3 · Возврат и контроли",
                              "4 · Поведение пользователей", "5 · Продуктовые выводы"])

with t1:
    c = dq["counts"]
    a, b, d = st.columns(3)
    a.metric("Пользователи в выборке", f"{c['users']:,}".replace(",", " "))
    b.metric("Уникальные треки", f"{c['items']:,}".replace(",", " "))
    d.metric("События в журнале", f"{c['clean']:,}".replace(",", " "))
    st.caption(f"Yambda flat/50m, ревизия {prov['revision'][:8]}. Время относительное: сутки 0–300. "
               f"История — 28 суток до дня {cut}, проверка — 7 суток после.")
    k = V("kpi").set_index("metric")
    cards = [("hidden_rate", "Доля скрытых пар", "Скрытые S / регулярные пары R у активных пользователей"),
             ("user_reach", "Охват пользователей", "Активные с хотя бы одним S / все активные"),
             ("hidden_q_share", "Доля прослушиваний на S", "Q на парах S / все Q активных пользователей"),
             ("like0_rate", "Пары без лайка", "Регулярные пары без like / все регулярные пары у активных")]
    for col, (m, title, hint) in zip(st.columns(4), cards):
        r = k.loc[m]
        col.metric(title, pct(r.rate))
        col.caption(f"{hint}. {frac(r.n, r.d)}. 95% ДИ {pct(r.lo95)} – {pct(r.hi95)}")
    st.info("S — регулярная пара (≥5 Q, ≥3 суточных интервала, размах ≥7 суток) без like, unlike, dislike и undislike в истории. "
            "Q — прослушивание с долей строго >50%. Активный пользователь: ≥20 Q и ≥7 активных суток в окне.")

with t2:
    df = V("definitions").assign(criterion=lambda x: x.criterion.map({"soft": "Мягкий", "medium": "Средний", "strict": "Строгий"}))
    fig = px.bar(df, x="criterion", y="selected", text="selected",
                 labels={"criterion": "Критерий", "selected": "Число пар"}, title="Скрытые любимчики по трём критериям")
    st.plotly_chart(fig, width="stretch")
    st.caption("Три определения — альтернативы на общем знаменателе всех пар с Q у активных пользователей; складывать их нельзя. "
               "Мягкий: ≥2 Q без like. Средний: ≥3 Q, ≥2 дня, медиана доли ≥80%, без like. Строгий: S.")
    s = V("sensitivity")
    if s.empty:
        st.caption("Проверка порогов выполнена для основного дня отсечения 293.")
    else:
        fig = px.bar(s, x="variant", y="hidden", labels={"variant": "Вариант порога", "hidden": "Число кандидатов"},
                     title="Чувствительность к порогам (меняется один параметр)")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(s.assign(доля_S_R=s["rate"].map(pct), возврат=s.return_rate.map(pct))[["variant", "hidden", "regular", "доля_S_R", "возврат"]]
                     .rename(columns={"variant": "Вариант", "hidden": "S", "regular": "R"}), hide_index=True)
        st.caption("Выше порог числа Q — меньше кандидатов и выше будущий возврат. Базовые пороги выбраны до просмотра результата.")
    dist = V("distributions")
    dd = dist[dist.measure.isin(["q", "days"]) & dist.cohort.isin(names)].assign(cohort=lambda x: x.cohort.map(names))
    st.markdown("**Повторы (Q) и активные сутки в окне: медианы по группам**")
    st.dataframe(dd.pivot(index="cohort", columns="measure", values="p50").rename(columns={"q": "Медиана Q", "days": "Медиана суток"}))

with t3:
    v = V("validation")
    v = v[v.cohort.isin(["hidden", "repeat"]) & v.metric.isin(["return", "sustained"])]
    broad = V("raw_effect").query("control == 'liked_history'").rename(columns={"control_n": "n", "control_d": "d"})
    broad = broad.assign(cohort="liked_history", rate=lambda x: x.n / x.d)
    v = pd.concat([v, broad], ignore_index=True)
    names["liked_history"] = "Любой like в истории без отрицательной реакции"
    v = v.assign(Группа=v.cohort.map(names),
                 Исход=v.metric.map({"return": "Возврат ≥1 Q за 7 суток", "sustained": "Устойчивый: ≥2 Q в ≥2 суток"}))
    fig = px.bar(v, x="Группа", y="rate", color="Исход", barmode="group", hover_data=["n", "d"],
                 labels={"rate": "Доля пар"}, title="Будущий возврат по группам")
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(v[["Группа", "Исход", "n", "d"]].rename(columns={"n": "Числитель", "d": "Знаменатель"}), hide_index=True)
    st.caption("Знаменатель — пары группы на день отсечения; пары без будущих прослушиваний считаются нулём. "
               "Группы различаются частотой Q: у 2–4 Q она ниже по определению.")
    m = V("matching").query("metric == 'return'")
    lab = {"liked": "С лайком (узкий контроль)", "liked_history": "С любым лайком в истории", "repeat": "2–4 Q без реакций"}
    m = m.assign(Контроль=m.control.map(lab), Охват=(m.matched / m.available_hidden).map(pct),
                 Разница=(m.delta * 100).round(2), нижн=(m.lo95 * 100).round(2), верхн=(m.hi95 * 100).round(2))
    st.markdown("**Разница S − контроль после подбора внутри пользователя, п. п.**")
    st.dataframe(m[["Контроль", "matched", "Охват", "Разница", "нижн", "верхн"]]
                 .rename(columns={"matched": "Подобрано S", "нижн": "ДИ нижн.", "верхн": "ДИ верхн."}), hide_index=True)
    st.caption("Популярность сопоставляется во всех сравнениях, частота Q — у лайкнутых контролей. Разница относится к парам, для которых нашёлся контроль.")
    nl = V("validation").query("metric == 'new_like' and cohort == 'hidden'").iloc[0]
    st.metric("Новый лайк за 7 суток у S", pct(nl.rate), help=frac(nl.n, nl.d))

with t4:
    seg = V("segments")
    labels = {"like_band": "Доля треков с лайком у пользователя", "organic_band": "Доля органических Q у пары",
              "popularity_band": "Популярность трека (слушатели с Q в окне)"}
    pick = st.selectbox("Срез", list(labels), format_func=labels.get)
    s = seg[seg.segment == pick].assign(share=lambda x: x.hidden / x.regular, ret=lambda x: x.returned_hidden / x.hidden)
    fig = px.bar(s, x="band", y="share", labels={"band": labels[pick], "share": "Доля S среди R"},
                 title="Доля скрытых пар среди регулярных")
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(s.assign(**{"S/R": s.share.map(pct), "Возврат S": s.ret.map(pct)})[["band", "users", "regular", "hidden", "S/R", "returned_hidden", "Возврат S"]]
                 .rename(columns={"band": "Группа", "users": "Пользователи", "regular": "R", "hidden": "S", "returned_hidden": "Возвратов S"}), hide_index=True)
    st.caption("Срезы описательные. Значения по группам меньше 30 пользователей следует читать с осторожностью.")

with t5:
    st.markdown("""
**Идея: плейлист «Ваши тайные любимчики».** Пользователь снова и снова слушает трек, но не ставит лайк. Сервис может использовать
регулярные возвращения как неявный сигнал и собрать персональный список.

- **Сигналы:** число Q, активные сутки, размах между первым и последним Q, отсутствие реакций в истории.
- **Польза пользователю:** возможность вернуться к трекам, которые он слушает, но не сохранил.
- **Польза сервису:** дополнительный сигнал для рекомендаций там, где лайков мало.
- **ML-задача:** ранжировать уже услышанные треки без лайка по вероятности устойчивого возврата в следующие 7 суток; оценка: PR-AUC, Precision@10 и Recall@10 против частотного правила. Модель в проекте не обучалась.
- **Ограничения:** это гипотеза; влияние на удержание и удовлетворённость нужно проверять экспериментом. Выводы относятся к выборке из 10 000 пользователей.
""")
