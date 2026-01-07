import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

# =========================
# PAGE CONFIG
# =========================
st.set_page_config(page_title="EURUSD Backtester", layout="wide")

# =========================
# LOAD DATA
# =========================
@st.cache_data
def load_data():
    df = pd.read_csv("data/EURUSD.csv")
    df["Date"] = pd.to_datetime(df.iloc[:, 0])
    return df[["Date", "Open", "High", "Low", "Close"]]

raw_df = load_data()

# =========================
# RESAMPLE TIMEFRAMES
# =========================
def resample_df(df, tf):
    rule = {
        "M1": "1min",
        "M5": "5min",
        "M15": "15min",
        "H1": "1H"
    }[tf]

    return (
        df.set_index("Date")
        .resample(rule)
        .agg({
            "Open": "first",
            "High": "max",
            "Low": "min",
            "Close": "last"
        })
        .dropna()
        .reset_index()
    )

# =========================
# SESSION STATE DEFAULTS
# =========================
defaults = {
    "i": 100,
    "play": False,
    "speed": 1,
    "rr": 2.0,
    "risk_pct": 1.0,
    "account": 10000.0,
    "trade": None,
    "tf": "M5"
}

for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

# =========================
# SIDEBAR — REPLAY
# =========================
st.sidebar.title("Replay")

c1, c2, c3 = st.sidebar.columns(3)
with c1:
    if st.button("▶ Play"):
        st.session_state.play = True
with c2:
    if st.button("⏸ Pause"):
        st.session_state.play = False
with c3:
    if st.button("🔁 Replay"):
        st.session_state.i = 100
        st.session_state.play = False
        st.session_state.trade = None

st.session_state.speed = st.sidebar.slider("Speed", 1, 10, st.session_state.speed)

# =========================
# ACCOUNT CONTROLS
# =========================
st.sidebar.subheader("Account")

st.session_state.account = st.sidebar.number_input(
    "Account Size ($)",
    min_value=100.0,
    value=st.session_state.account,
    step=500.0
)

st.session_state.risk_pct = st.sidebar.slider(
    "Risk % per Trade",
    0.25, 5.0, st.session_state.risk_pct, 0.25
)

risk_cash = st.session_state.account * (st.session_state.risk_pct / 100)

st.sidebar.markdown(f"**Risk Amount:** ${risk_cash:,.2f}")

# =========================
# TIMEFRAME
# =========================
st.session_state.tf = st.sidebar.selectbox(
    "Timeframe",
    ["M1", "M5", "M15", "H1"],
    index=["M1", "M5", "M15", "H1"].index(st.session_state.tf)
)

df = resample_df(raw_df, st.session_state.tf)

# =========================
# TRADE SETUP
# =========================
st.sidebar.subheader("Trade")

st.session_state.rr = st.sidebar.slider("Risk / Reward", 1.0, 5.0, st.session_state.rr, 0.5)

buy, sell = st.sidebar.columns(2)

current_price = df.iloc[st.session_state.i]["Close"]
avg_range = (df["High"] - df["Low"]).mean()

if buy.button("🟢 BUY") and st.session_state.trade is None:
    sl = current_price - avg_range
    tp = current_price + st.session_state.rr * (current_price - sl)

    st.session_state.trade = {
        "type": "buy",
        "entry": current_price,
        "sl": sl,
        "tp": tp,
        "open_index": st.session_state.i
    }

if sell.button("🔴 SELL") and st.session_state.trade is None:
    sl = current_price + avg_range
    tp = current_price - st.session_state.rr * (sl - current_price)

    st.session_state.trade = {
        "type": "sell",
        "entry": current_price,
        "sl": sl,
        "tp": tp,
        "open_index": st.session_state.i
    }

# =========================
# REPLAY ENGINE
# =========================
if st.session_state.play:
    st.session_state.i += 1

    if st.session_state.i >= len(df):
        st.session_state.play = False
    else:
        st_autorefresh(
            interval=int(300 / st.session_state.speed),
            key="replay"
        )

# =========================
# TRADE TP / SL CHECK (FIXED)
# =========================
if st.session_state.trade:
    t = st.session_state.trade

    # Do NOT evaluate on entry candle
    if st.session_state.i > t["open_index"]:
        candle = df.iloc[st.session_state.i]

        hit_tp = hit_sl = False

        if t["type"] == "buy":
            hit_sl = candle["Low"] <= t["sl"]
            hit_tp = candle["High"] >= t["tp"]
        else:
            hit_sl = candle["High"] >= t["sl"]
            hit_tp = candle["Low"] <= t["tp"]

        # If both hit → assume SL first (worst case)
        if hit_sl:
            st.session_state.account -= risk_cash
            result = "SL HIT"
        elif hit_tp:
            st.session_state.account += risk_cash * st.session_state.rr
            result = "TP HIT"
        else:
            result = None

        # Close trade ONLY ONCE
        if result:
            st.session_state.trade = None
            st.session_state.play = False


# =========================
# CHART DATA
# =========================
data = df.iloc[:st.session_state.i]

fig = go.Figure()

fig.add_trace(go.Candlestick(
    x=data["Date"],
    open=data["Open"],
    high=data["High"],
    low=data["Low"],
    close=data["Close"]
))

# =========================
# TRADE LINES
# =========================
if st.session_state.trade:
    t = st.session_state.trade
    fig.add_hline(y=t["entry"], line_dash="dash", line_color="yellow", annotation_text="Entry")
    fig.add_hline(y=t["sl"], line_color="red", annotation_text="SL")
    fig.add_hline(y=t["tp"], line_color="green", annotation_text="TP")

fig.update_layout(
    template="plotly_dark",
    height=700,
    xaxis_rangeslider_visible=False,
    title=f"EURUSD Backtesting — {st.session_state.tf}"
)

st.plotly_chart(fig, use_container_width=True)

# =========================
# INFO
# =========================
st.markdown(
    f"""
    **Account Balance:** ${st.session_state.account:,.2f}  
    **Risk per Trade:** ${risk_cash:,.2f}  
    **RR:** {st.session_state.rr}  
    **Candle:** {st.session_state.i}
    """
)
