import pandas as pd
import plotly.express as px
import streamlit as st

REQUIRED = ["date", "category", "store", "amount", "payment_method"]

st.set_page_config(page_title="소비 데이터 분석", page_icon="💳", layout="wide")
st.title("💳 소비 데이터 분석 서비스")
st.caption("엑셀 파일(.xlsx)을 업로드하면 소비 패턴을 자동으로 분석합니다.")


@st.cache_data(show_spinner=False)
def load(file) -> pd.DataFrame:
    """필수 컬럼을 모두 가진 첫 번째 시트를 읽어 정제한다."""
    sheets = pd.read_excel(file, sheet_name=None)
    for df in sheets.values():
        df = df.rename(columns=lambda c: str(c).strip().lower())
        if set(REQUIRED).issubset(df.columns):
            df = df[REQUIRED].dropna(subset=["date", "amount"]).copy()
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
            return df.dropna(subset=["date", "amount"]).sort_values("date")
    raise ValueError(f"필수 컬럼({', '.join(REQUIRED)})을 가진 시트를 찾지 못했습니다.")


uploaded = st.file_uploader("엑셀 파일 업로드", type=["xlsx", "xls"])
if uploaded is None:
    st.info("date, category, store, amount, payment_method 컬럼이 있는 엑셀 파일을 올려주세요.")
    st.stop()

try:
    df = load(uploaded)
except Exception as e:
    st.error(f"파일을 읽을 수 없습니다: {e}")
    st.stop()

# ---- 사이드바 필터 ----
with st.sidebar:
    st.header("필터")
    dmin, dmax = df["date"].min().date(), df["date"].max().date()
    period = st.date_input("기간", (dmin, dmax), min_value=dmin, max_value=dmax)
    cats = st.multiselect("카테고리", sorted(df["category"].unique()), default=sorted(df["category"].unique()))
    pays = st.multiselect("결제 수단", sorted(df["payment_method"].unique()), default=sorted(df["payment_method"].unique()))

if isinstance(period, tuple) and len(period) == 2:
    df = df[(df["date"].dt.date >= period[0]) & (df["date"].dt.date <= period[1])]
df = df[df["category"].isin(cats) & df["payment_method"].isin(pays)]

if df.empty:
    st.warning("선택한 조건에 해당하는 데이터가 없습니다.")
    st.stop()

# ---- 요약 지표 ----
c1, c2, c3, c4 = st.columns(4)
c1.metric("총 지출", f"{df['amount'].sum():,.0f}원")
c2.metric("거래 건수", f"{len(df):,}건")
c3.metric("평균 지출", f"{df['amount'].mean():,.0f}원")
c4.metric("최대 지출", f"{df['amount'].max():,.0f}원")

tab1, tab2, tab3, tab4 = st.tabs(["① 시간 흐름", "② 월별 카테고리 강도", "③ 결제 수단별 지출", "원본 데이터"])

# 1) 시간 흐름 라인 차트
with tab1:
    st.subheader("시간 흐름에 따른 소비 패턴")
    unit = st.radio("집계 단위", ["일별", "주별", "월별"], horizontal=True)
    rule = {"일별": "D", "주별": "W", "월별": "MS"}[unit]
    ts = df.set_index("date")["amount"].resample(rule).sum().reset_index()
    fig = px.line(ts, x="date", y="amount", markers=True, labels={"date": "날짜", "amount": "지출액(원)"})
    fig.update_traces(line_color="#2563eb")
    if unit != "월별" and len(ts) >= 7:
        ts["이동평균"] = ts["amount"].rolling(7 if unit == "일별" else 4, min_periods=1).mean()
        fig.add_scatter(x=ts["date"], y=ts["이동평균"], mode="lines", name="이동평균",
                        line=dict(color="#f97316", dash="dash"))
    st.plotly_chart(fig, use_container_width=True)
    peak = ts.loc[ts["amount"].idxmax()]
    st.caption(f"가장 지출이 큰 {unit} 구간: {peak['date']:%Y-%m-%d} ({peak['amount']:,.0f}원)")

# 2) 월별 카테고리 히트맵
with tab2:
    st.subheader("월별 카테고리 소비 강도")
    pv = (df.assign(month=df["date"].dt.to_period("M").astype(str))
            .pivot_table(index="category", columns="month", values="amount", aggfunc="sum", fill_value=0))
    fig = px.imshow(pv, text_auto=",.0f", aspect="auto", color_continuous_scale="YlOrRd",
                    labels={"x": "월", "y": "카테고리", "color": "지출액(원)"})
    fig.update_xaxes(side="top")
    st.plotly_chart(fig, use_container_width=True)
    top = pv.stack().idxmax()
    st.caption(f"가장 소비가 집중된 곳: {top[1]} · {top[0]} ({pv.stack().max():,.0f}원)")

# 3) 결제 수단별 막대 차트
with tab3:
    st.subheader("결제 수단별 총 지출 차이")
    pay = df.groupby("payment_method")["amount"].agg(총지출="sum", 건수="count").reset_index()
    pay = pay.sort_values("총지출", ascending=False)
    fig = px.bar(pay, x="payment_method", y="총지출", text="총지출", color="payment_method",
                 labels={"payment_method": "결제 수단", "총지출": "총 지출(원)"})
    fig.update_traces(texttemplate="%{text:,.0f}")
    fig.update_layout(showlegend=False)
    st.plotly_chart(fig, use_container_width=True)
    pay["비중(%)"] = (pay["총지출"] / pay["총지출"].sum() * 100).round(1)
    st.dataframe(pay, hide_index=True, use_container_width=True)

with tab4:
    st.dataframe(df, hide_index=True, use_container_width=True)
