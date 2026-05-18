# app.py
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from io import BytesIO

# --- Настройка страницы ---
st.set_page_config(
    page_title="Анализ зарплат и инфляции",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Заголовок ---
st.title("💰 Анализ реальных зарплат с учётом инфляции")
st.markdown(
    "Загрузите два файла Excel: со **средними зарплатами по отраслям** и с **годовой инфляцией (ИПЦ)**. "
    "Приложение рассчитает реальную зарплату в ценах выбранного года и покажет динамику."
)

# --- Вспомогательные функции с кэшированием ---
@st.cache_data
def load_salary_data(file: BytesIO) -> pd.DataFrame:
    """Читает файл зарплат и приводит к длинному формату."""
    df = pd.read_excel(file, header=0)
    df = df.rename(columns={df.columns[0]: "Отрасль"})
    df["Отрасль"] = df["Отрасль"].astype(str).str.strip()
    df_long = df.melt(
        id_vars="Отрасль", var_name="Год", value_name="Зарплата"
    )
    df_long["Год"] = pd.to_numeric(df_long["Год"], errors="coerce")
    df_long["Зарплата"] = pd.to_numeric(df_long["Зарплата"], errors="coerce")
    df_long = df_long.dropna(subset=["Год", "Зарплата"])
    return df_long

@st.cache_data
def load_inflation_data(file: BytesIO) -> pd.DataFrame:
    """Читает файл инфляции и оставляет только столбец 'Всего' (годовая инфляция)."""
    df = pd.read_excel(file, header=0)
    year_col = df.columns[0]
    df = df[[year_col, "Всего"]].copy()
    df.columns = ["Год", "Инфляция"]
    df["Год"] = pd.to_numeric(df["Год"], errors="coerce")
    df["Инфляция"] = pd.to_numeric(df["Инфляция"], errors="coerce")
    df = df.dropna(subset=["Год", "Инфляция"])
    return df

@st.cache_data
def merge_data(salary_df: pd.DataFrame, inflation_df: pd.DataFrame) -> pd.DataFrame:
    """Объединяет данные зарплат с инфляцией по году и считает реальную зарплату."""
    merged = salary_df.merge(inflation_df, on="Год", how="inner")
    min_year = merged["Год"].min()
    years = merged[["Год", "Инфляция"]].drop_duplicates().sort_values("Год")
    cpi_cum = {}
    cumulative = 1.0
    for _, row in years.iterrows():
        cumulative *= 1 + row["Инфляция"] / 100.0
        cpi_cum[row["Год"]] = cumulative
    merged["ИПЦ_накопленный"] = merged["Год"].map(cpi_cum)
    merged["Реальная зарплата"] = merged["Зарплата"] / merged["ИПЦ_накопленный"]
    return merged, min_year

# --- Боковая панель: загрузка файлов ---
st.sidebar.header("📂 Загрузка данных")

salary_file = st.sidebar.file_uploader(
    "Файл со средними зарплатами (xlsx)", type=["xlsx"], key="salary"
)
inflation_file = st.sidebar.file_uploader(
    "Файл с инфляцией (xlsx)", type=["xlsx"], key="inflation"
)

if salary_file and inflation_file:
    try:
        salary_df = load_salary_data(salary_file)
        inflation_df = load_inflation_data(inflation_file)

        common_years = set(salary_df["Год"].unique()) & set(inflation_df["Год"].unique())
        if not common_years:
            st.error("❌ Нет общих годов в двух файлах. Проверьте данные.")
            st.stop()

        merged_df, base_year = merge_data(salary_df, inflation_df)
        all_years = sorted(common_years)

        st.success(f"✅ Данные загружены. Период: {min(all_years)}–{max(all_years)}")

        # Выбор отрасли
        all_sectors = sorted(merged_df["Отрасль"].unique())
        selected_sectors = st.multiselect(
            "Выберите одну или несколько отраслей для анализа:",
            options=all_sectors,
            default=all_sectors[:1],
        )

        if not selected_sectors:
            st.warning("Выберите хотя бы одну отрасль, чтобы увидеть графики.")
            st.stop()

        filtered = merged_df[merged_df["Отрасль"].isin(selected_sectors)].copy()

        # Вкладки
        tab1, tab2, tab3, tab4 = st.tabs(
            [
                "📈 Динамика зарплат и инфляции",
                "💰 Реальная зарплата",
                "📊 Сравнительный анализ",
                "📋 Таблица данных",
            ]
        )

        # ---------- TAB 1: Динамика зарплат и инфляции ----------
        with tab1:
            st.subheader("Номинальная зарплата и годовая инфляция")
            fig = go.Figure()

            for sector in selected_sectors:
                sector_data = filtered[filtered["Отрасль"] == sector]
                fig.add_trace(
                    go.Scatter(
                        x=sector_data["Год"],
                        y=sector_data["Зарплата"],
                        mode="lines+markers",
                        name=f"{sector} (ном. зарплата)",
                    )
                )

            inflation_trace = go.Scatter(
                x=inflation_df["Год"],
                y=inflation_df["Инфляция"],
                mode="lines+markers",
                name="Инфляция (%)",
                yaxis="y2",
                line=dict(dash="dot", color="red"),
            )
            fig.add_trace(inflation_trace)

            fig.update_layout(
                title="Номинальная зарплата vs инфляция",
                xaxis_title="Год",
                yaxis_title="Зарплата (руб.)",
                yaxis2=dict(
                    title="Инфляция (%)",
                    overlaying="y",
                    side="right",
                ),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                hovermode="x unified",
            )
            st.plotly_chart(fig, use_container_width=True)

            # Темпы роста номинальной зарплаты (если выбрана одна отрасль)
            if len(selected_sectors) == 1:
                sector = selected_sectors[0]
                sec = filtered[filtered["Отрасль"] == sector].sort_values("Год")
                sec["Рост зарплаты (%)"] = sec["Зарплата"].pct_change() * 100
                st.markdown(f"**Темпы роста номинальной зарплаты в отрасли «{sector}» (%)**")
                fig2 = px.line(
                    sec,
                    x="Год",
                    y="Рост зарплаты (%)",
                    markers=True,
                    title=f"Годовой прирост зарплаты – {sector}",
                )
                fig2.add_scatter(
                    x=inflation_df["Год"],
                    y=inflation_df["Инфляция"],
                    mode="lines+markers",
                    name="Инфляция (%)",
                    line=dict(dash="dot", color="red"),
                )
                st.plotly_chart(fig2, use_container_width=True)

        # ---------- TAB 2: Реальная зарплата ----------
        with tab2:
            st.subheader(f"Реальная зарплата в ценах {base_year} года")
            base_year_choice = st.selectbox(
                "Базовый год для расчёта реальной зарплаты:",
                options=all_years,
                index=all_years.index(base_year) if base_year in all_years else 0,
            )
            base_cpi = merged_df[merged_df["Год"] == base_year_choice]["ИПЦ_накопленный"].iloc[0]
            filtered_local = filtered.copy()
            filtered_local["Реальная зарплата (новый базовый год)"] = (
                filtered_local["Зарплата"] / filtered_local["ИПЦ_накопленный"] * base_cpi
            )

            fig_real = px.line(
                filtered_local,
                x="Год",
                y="Реальная зарплата (новый базовый год)",
                color="Отрасль",
                markers=True,
                title=f"Реальная зарплата в ценах {base_year_choice} года",
                labels={"Реальная зарплата (новый базовый год)": "Реальная зарплата (руб.)"},
            )
            st.plotly_chart(fig_real, use_container_width=True)

            st.info(
                "Реальная зарплата показывает покупательную способность: "
                "сколько товаров/услуг можно было купить на эту сумму в ценах выбранного года."
            )

        # ---------- TAB 3: Сравнительный анализ (ФИЛЬТРУЕТСЯ ПО ВЫБРАННЫМ ОТРАСЛЯМ) ----------
        with tab3:
            st.subheader("📊 Дополнительные аналитические графики")
            st.caption("Все графики ниже учитывают только выбранные отрасли.")

            # --- 3.1 Сравнение зарплат за выбранный год (только выбранные отрасли) ---
            st.markdown("#### Сравнение номинальных зарплат за конкретный год")
            selected_year = st.selectbox("Выберите год:", options=all_years, key="year_bar")
            year_data = filtered[filtered["Год"] == selected_year]  # фильтруем по selected_sectors
            if not year_data.empty:
                fig_bar = px.bar(
                    year_data.sort_values("Зарплата", ascending=True),
                    x="Зарплата",
                    y="Отрасль",
                    orientation="h",
                    title=f"Номинальные зарплаты выбранных отраслей, {selected_year} г.",
                    color="Зарплата",
                    color_continuous_scale="Viridis",
                )
                fig_bar.update_layout(yaxis=dict(dtick=1), height=400)
                st.plotly_chart(fig_bar, use_container_width=True)
            else:
                st.warning("Нет данных за выбранный год для выбранных отраслей.")

            # --- 3.2 Рост реальной зарплаты за весь период (только выбранные отрасли) ---
            st.markdown("#### Рост реальной зарплаты (последний год к первому)")
            # Группируем только по отраслям, присутствующим в filtered
            real_growth = filtered.groupby("Отрасль").apply(
                lambda g: (g[g["Год"] == g["Год"].max()]["Реальная зарплата"].values[0] /
                           g[g["Год"] == g["Год"].min()]["Реальная зарплата"].values[0] - 1) * 100
                if len(g) >= 2 and g["Год"].min() != g["Год"].max() else None
            ).dropna().reset_index(name="Рост реальной зарплаты (%)")
            if not real_growth.empty:
                real_growth = real_growth.sort_values("Рост реальной зарплаты (%)", ascending=True)
                fig_growth = px.bar(
                    real_growth,
                    x="Рост реальной зарплаты (%)",
                    y="Отрасль",
                    orientation="h",
                    title="Изменение реальной зарплаты за весь период (%)",
                    color="Рост реальной зарплаты (%)",
                    color_continuous_scale="RdBu",
                    text="Рост реальной зарплаты (%)",
                )
                fig_growth.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
                fig_growth.update_layout(yaxis=dict(dtick=1), height=400)
                st.plotly_chart(fig_growth, use_container_width=True)
                st.caption("Реальная зарплата рассчитана в ценах первого года периода.")
            else:
                st.warning("Недостаточно данных для расчёта роста (нужно минимум два разных года).")

            # --- 3.3 Тепловая карта номинальных зарплат (только выбранные отрасли) ---
            st.markdown("#### Тепловая карта номинальных зарплат")
            heat_data = filtered.pivot_table(
                index="Отрасль", columns="Год", values="Зарплата", aggfunc="mean"
            )
            if not heat_data.empty:
                # Сортируем отрасли по средней зарплате за последний год (если есть)
                last_year = max(all_years)
                if last_year in heat_data.columns:
                    heat_data = heat_data.sort_values(by=last_year, ascending=True)
                fig_heat = px.imshow(
                    heat_data,
                    labels=dict(x="Год", y="Отрасль", color="Зарплата (руб.)"),
                    title="Номинальные зарплаты по выбранным отраслям и годам",
                    aspect="auto",
                    color_continuous_scale="YlOrRd",
                )
                fig_heat.update_layout(height=500)
                st.plotly_chart(fig_heat, use_container_width=True)
            else:
                st.warning("Нет данных для построения тепловой карты.")

            # --- 3.4 Накопленная инфляция (ИПЦ) – не зависит от отраслей, показываем всегда ---
            st.markdown("#### Накопленный рост цен (ИПЦ)")
            cpi_data = merged_df[["Год", "ИПЦ_накопленный"]].drop_duplicates().sort_values("Год")
            fig_cpi = px.line(
                cpi_data,
                x="Год",
                y="ИПЦ_накопленный",
                markers=True,
                title="Накопленный индекс потребительских цен (база = первый год)",
                labels={"ИПЦ_накопленный": "ИПЦ (раз)"},
            )
            fig_cpi.add_hline(y=1.0, line_dash="dash", line_color="gray")
            st.plotly_chart(fig_cpi, use_container_width=True)
            st.caption("Показывает, во сколько раз выросли цены по сравнению с первым годом.")

        # ---------- TAB 4: Таблица данных ----------
        with tab4:
            st.subheader("Данные после обработки")
            show_cols = ["Год", "Отрасль", "Зарплата", "Инфляция", "ИПЦ_накопленный", "Реальная зарплата"]
            st.dataframe(
                filtered[show_cols].sort_values(["Отрасль", "Год"]),
                use_container_width=True,
            )
            csv = filtered[show_cols].to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Скачать таблицу как CSV",
                data=csv,
                file_name="real_salaries.csv",
                mime="text/csv",
            )

    except Exception as e:
        st.error(f"❌ Ошибка при обработке файлов: {e}")
        st.stop()

else:
    st.info("👈 Загрузите оба файла в боковой панели, чтобы начать анализ.")
    st.markdown(
        """
        **Ожидаемый формат файлов:**
        - **Зарплаты**: строки – отрасли, столбцы – года (2017–2025), значения – средняя зарплата.
        - **Инфляция**: столбец "Год", столбцы с месячной инфляцией и столбец "Всего" (годовая инфляция).
        """
    )