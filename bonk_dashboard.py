import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from bonk_data import (API_URL, CONTRACTS, DEXSCREENER_URL, get_json, nested, parse_markets,
                       parse_pools, pct)

# ─────────────────────────────── Config ───────────────────────────────
LOGO_URL = "https://images.cryptorank.io/coins/150x150.bonk1672306100278.png"
TOP_N = 15          # bars per ranking chart
TOP_GROUPS = 8      # series in over-time charts, the rest become "Others"
DEFAULT_BANDS = [0.001, 0.0025, 0.005, 0.0075, 0.01, 0.015, 0.02, 0.025, 0.05, 0.1, 0.25]
HISTORY_PATH = Path(__file__).parent / "data" / "bonk_daily_history.csv"
HISTORY_URL = os.environ.get("BONK_HISTORY_URL", "")

ORANGE, YELLOW, RED, GREY = "#f87600", "#fcc901", "#dd2126", "#c4beb6"
PALETTE = [ORANGE, YELLOW, RED, "#ffa94d", "#ffe27a", "#ee6c70", "#a84f00", "#a88600", "#8f1519",
           "#ffd0a1", "#fff0b3", "#f6b0b2"]
SCALE = [[0.0, YELLOW], [0.5, ORANGE], [1.0, RED]]

st.set_page_config(page_title="BONK Markets Dashboard", page_icon=LOGO_URL, layout="wide",
                   initial_sidebar_state="collapsed")

template = go.layout.Template(pio.templates["plotly_white"])
template.layout.colorway = PALETTE
template.layout.font = dict(family="Inter, Segoe UI, sans-serif", color="#1c1917", size=13)
template.layout.paper_bgcolor = "#ffffff"
template.layout.plot_bgcolor = "#ffffff"
pio.templates["bonk"] = template
px.defaults.template = "bonk"
px.defaults.color_discrete_sequence = PALETTE

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap');
html, body, .stApp {{font-family: 'Inter', 'Segoe UI', sans-serif;}}
[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"] {{display:none;}}
.block-container {{padding-top: 3.5rem; max-width: 1400px;}}
.hero {{display:flex; align-items:center; gap:18px; flex-wrap:wrap; padding:22px 26px; border-radius:18px;
        background:linear-gradient(110deg,{RED} 0%,{ORANGE} 55%,{YELLOW} 100%); margin-bottom:14px;}}
.hero img {{width:72px; height:72px; border-radius:50%; background:#fff; padding:3px;}}
.hero h1 {{color:#fff; margin:0; padding:0; font-size:30px; font-weight:800; text-shadow:0 1px 3px rgba(0,0,0,.3);}}
.hero p {{color:#fff; margin:4px 0 0 0; font-size:15px; max-width:900px; text-shadow:0 1px 3px rgba(0,0,0,.35);}}
.links a {{display:inline-block; margin:0 8px 8px 0; padding:6px 14px; border-radius:999px; background:#fff;
           border:1px solid #eadfd2; color:#1c1917; text-decoration:none; font-weight:600; font-size:14px;}}
.links a:hover {{border-color:{ORANGE}; color:{ORANGE};}}
.links img {{height:18px; width:18px; border-radius:4px; vertical-align:middle; margin-right:6px; object-fit:contain;}}
.kpi {{background:#fff; border:1px solid #eee6dc; border-top:4px solid {ORANGE}; border-radius:14px;
       padding:14px 16px; margin-bottom:14px; min-height:132px; box-shadow:0 2px 10px rgba(28,25,23,.05);}}
.kpi .l {{font-size:12px; font-weight:700; color:#78716c; text-transform:uppercase; letter-spacing:.04em;}}
.kpi .v {{font-size:26px; font-weight:800; line-height:1.35; word-break:break-word;}}
.kpi .s {{font-size:13px; font-weight:600;}}
.sec {{background:#fff; border:1px solid #eee6dc; border-top:4px solid {ORANGE}; border-radius:14px;
       padding:14px 20px; margin:30px 0 16px 0; width:100%; box-sizing:border-box; box-shadow:0 2px 10px rgba(28,25,23,.05);}}
.sec .t {{font-size:22px; font-weight:800; line-height:1.3;}}
.sec .d {{font-size:13px; font-weight:600; color:#78716c; margin-top:2px;}}
[data-testid="stPlotlyChart"] {{background:#fff; border:1px solid #eee6dc; border-radius:14px; overflow:hidden;}}
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────── Charts ───────────────────────────────
def show(fig, height=440, legend_top=False):
    fig.update_layout(height=height, title=dict(x=0.02, xanchor="left", font=dict(size=18)))
    fig.update_layout(margin_t=100 if legend_top else 70)
    if legend_top:
        fig.update_layout(legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", title=None))
    st.plotly_chart(fig, width="stretch", theme=None)


EXCHANGE_LOGOS = {name: f"https://s2.coinmarketcap.com/static/img/exchanges/64x64/{i}.png" for name, i in {
    "binance": 270, "coinbase": 89, "okx": 294, "bybit": 521, "kraken": 24, "kucoin": 311, "upbit": 351,
    "bithumb": 200, "mexc": 544, "gate": 302, "htx": 102, "bitfinex": 37, "bitstamp": 70, "bitvavo": 520,
}.items()}
EXCHANGE_LOGOS["bitget"] = "https://s2.coinmarketcap.com/static/img/coins/64x64/11092.png"


EXCHANGE_LOGOS.update({
    "bitrue": "https://images.cryptorank.io/funds/150x150.bitrue1669800831133.png",
    "whitebit": "https://images.cryptorank.io/exchanges/150x150.white_bit_futures1671811346767.png",
    "xt": "https://images.cryptorank.io/coins/150x150.xt_com_token1765441051463.png",
    "bitunix": "https://images.cryptorank.io/exchanges/150x150.bitunix1743758313781.png",
})


def logo_for(name):
    n = str(name).strip().lower()
    return EXCHANGE_LOGOS.get(n) or next((u for k, u in EXCHANGE_LOGOS.items() if n.startswith(k)), None)


def logos_on_hbar(fig, categories, left=170):
    """Logo + name left of each horizontal bar. `categories` are in bottom-to-top order."""
    fig.update_yaxes(categoryorder="array", categoryarray=list(categories), showticklabels=False, title=None)
    for i, name in enumerate(categories):
        url = logo_for(name)
        if url:
            fig.add_layout_image(source=url, xref="paper", yref="y", x=0, y=i, sizex=0.045, sizey=0.75,
                                 xanchor="right", yanchor="middle", sizing="contain", layer="above")
        fig.add_annotation(x=0, y=i, xref="paper", yref="y", text=str(name), showarrow=False,
                           xanchor="right", yanchor="middle", xshift=-(32 if url else 6))
    fig.update_layout(margin_l=left)


def headroom(fig, pad=0.2):
    vals = [float(v) for t in fig.data if t.x is not None for v in t.x if v is not None and not pd.isna(v)]
    if vals:
        lo, hi = min(vals + [0.0]), max(vals + [0.0])
        span = (hi - lo) or 1.0
        fig.update_xaxes(range=[lo - pad * span if lo < 0 else 0, hi + pad * span if hi > 0 else 0])


def donut(s, title, colors=None):
    s = s[s > 0]
    share = s / s.sum() * 100
    labels = [f"{n} · {v:.2f}%" for n, v in share.items()]
    cols = [(colors or {}).get(n, GREY if n == "Others" else PALETTE[i % len(PALETTE)])
            for i, n in enumerate(s.index)]
    fig = go.Figure(go.Pie(labels=labels, values=s.values, hole=0.55, sort=False, direction="clockwise",
                           marker=dict(colors=cols, line=dict(color="#fff", width=2)),
                           textinfo="percent", textposition="inside",
                           hovertemplate="%{label}<br>$%{value:,.0f}<extra></extra>"))
    fig.update_layout(template="bonk", title=title, margin=dict(l=20, r=20, b=20),
                      uniformtext=dict(minsize=11, mode="hide"))
    return fig


def top_with_others(s, n):
    s = s.sort_values(ascending=False)
    if len(s) <= n:
        return s
    top = s.iloc[:n].copy()
    top["Others"] = s.iloc[n:].sum()
    return top


def over_time(d, key, title, order, colors, normalized=False):
    g = d.groupby(["day", key], as_index=False)["volume"].sum()
    fig = px.bar(g, x="day", y="volume", color=key, title=title, color_discrete_map=colors,
                 category_orders={"day": sorted(g["day"].unique()), key: order})
    fig.update_layout(barmode="stack", xaxis_title=None, xaxis_type="category",
                      yaxis_title="Volume (USD)", legend=dict(orientation="h", y=-0.18, title=None))
    if normalized:
        fig.update_layout(barnorm="percent", yaxis_title="Share (%)", yaxis_ticksuffix="%")
    return fig


# ─────────────────────────────── Format ───────────────────────────────
def fmt_usd(n):
    if n is None or pd.isna(n):
        return "—"
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return f"${n / div:,.2f}{suf}"
    return f"${n:,.2f}"


def fmt_price(p):
    """Four significant digits, so micro prices such as 0.000001878 stay readable."""
    if p is None or pd.isna(p) or p == 0:
        return "—"
    if abs(p) >= 1:
        return f"{p:,.2f}"
    return np.format_float_positional(p, precision=4, fractional=False, trim="-")


def kpi(col, label, value, sub="", color="#78716c"):
    col.markdown(f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div>'
                 f'<div class="s" style="color:{color}">{sub}</div></div>', unsafe_allow_html=True)


def change(chg, label):
    if chg is None or pd.isna(chg):
        return "N/A", "#78716c"
    arrow = "▲" if chg > 0 else "▼" if chg < 0 else "●"
    color = "#15803d" if chg > 0 else RED if chg < 0 else "#78716c"
    return f"{arrow} {chg:+.2f}% vs {label}", color


# ─────────────────────────────── Data ─────────────────────────────────
@st.cache_data(ttl=600, show_spinner="Fetching data from DefiLlama...")
def fetch(url):
    return get_json(url)


@st.cache_data(ttl=600, show_spinner="Fetching on-chain pools from DexScreener...")
def fetch_pools():
    rows, failed = [], []
    for chain, (chain_id, address, _, _) in CONTRACTS.items():
        try:
            rows += parse_pools(chain, address, get_json(DEXSCREENER_URL.format(chain=chain_id, address=address)))
        except Exception:
            failed.append(chain)
    df = pd.DataFrame(rows)
    for c in ("price_usd", "price_chg", "volume", "liquidity", "buys", "sells"):
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df, failed


@st.cache_data(ttl=600, show_spinner=False)
def load_history(url, path):
    cols = ["date", "exchange", "pair", "volume", "volume_prev"]
    try:
        if not url and not Path(path).exists():
            return pd.DataFrame(columns=cols)
        h = pd.read_csv(url or path)[cols]
    except Exception:
        return pd.DataFrame(columns=cols)
    h["date"] = pd.to_datetime(h["date"], errors="coerce").dt.normalize()
    for c in ("volume", "volume_prev"):
        h[c] = pd.to_numeric(h[c], errors="coerce")
    return h.dropna(subset=["date"])


try:
    data = fetch(API_URL)
except Exception as e:
    st.error(f"Could not fetch the API: {e}")
    st.info("Open the API URL in your browser, save the JSON, and upload it below.")
    st.code(API_URL)
    uploaded = st.file_uploader("Upload JSON", type="json")
    if uploaded is None:
        st.stop()
    data = json.load(uploaded)

f = parse_markets(data)
if f.empty:
    st.error("No markets were found in the API response.")
    st.stop()
bands = data.get("depth_bands") or DEFAULT_BANDS

# ─────────────────────────────── Aggregates ───────────────────────────
total_vol = f["volume"].sum()
total_prev = f["volume_prev"].sum(min_count=1)
f["share"] = f["volume"] / total_vol * 100 if total_vol > 0 else 0.0

ex_agg = (f.groupby("exchange")
          .agg(volume=("volume", "sum"), volume_prev=("volume_prev", lambda s: s.sum(min_count=1)),
               markets=("pair", "count"), pairs=("pair", "nunique"), venue=("venue", "first"))
          .reset_index().sort_values("volume", ascending=False).reset_index(drop=True))
ex_agg["vol_chg"] = np.where(ex_agg["volume_prev"] > 0,
                             (ex_agg["volume"] / ex_agg["volume_prev"] - 1) * 100, np.nan)
ex_agg["share"] = ex_agg["volume"] / total_vol * 100 if total_vol > 0 else 0.0

pair_agg = (f.groupby("pair").agg(volume=("volume", "sum"), exchanges=("exchange", "nunique"))
            .reset_index().sort_values("volume", ascending=False).reset_index(drop=True))
pair_agg["share"] = pair_agg["volume"] / total_vol * 100 if total_vol > 0 else 0.0

hist = load_history(HISTORY_URL, str(HISTORY_PATH))
today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
live = f[["exchange", "pair", "volume", "volume_prev"]].assign(date=today)
if hist.empty:
    hist_all = live.copy()
elif (hist["date"] == today).any():
    hist_all = hist.copy()
else:
    hist_all = pd.concat([hist, live], ignore_index=True)
hist_all["date"] = pd.to_datetime(hist_all["date"])
hist_all["day"] = hist_all["date"].dt.strftime("%Y-%m-%d")

h7 = hist_all[hist_all["date"] >= hist_all["date"].max() - pd.Timedelta(days=6)].copy()
n_days = h7["day"].nunique()
_mx = hist_all["date"].max()
hprev = hist_all[(hist_all["date"] < _mx - pd.Timedelta(days=6)) & (hist_all["date"] >= _mx - pd.Timedelta(days=13))]
n_prev = hprev["day"].nunique()
vol_prev7 = hprev["volume"].sum()
ex_prev7 = hprev.groupby("exchange")["volume"].sum()
HAS7 = n_days >= 2                      # 7d charts need at least two recorded days
HAS_PREV = n_days >= 7 and n_prev >= 7  # week-over-week needs two full weeks
vol_7d = h7["volume"].sum()
ex_7d = h7.groupby("exchange")["volume"].sum().sort_values(ascending=False)
pair_agg["volume_7d"] = pair_agg["pair"].map(h7.groupby("pair")["volume"].sum()).fillna(0)
pair_agg["share_7d"] = pair_agg["volume_7d"] / vol_7d * 100 if vol_7d > 0 else 0.0

# Stable colour per exchange across all charts
ex_top = ex_agg["exchange"].head(TOP_GROUPS).tolist()
ex_colors = {e: PALETTE[i % len(PALETTE)] for i, e in enumerate(ex_top)}
ex_colors["Others"] = GREY

seg = nested(data, "segments", "spot") or next(iter((data.get("segments") or {}).values()), {}) or {}
price_usd, price_chg = seg.get("price"), pct(seg.get("price_change_24h"))
if not price_usd:   # fallback: median of USD-quoted markets
    usd = f[f["quote"].isin(["USD", "USDT", "USDC"]) & (f["volume"] > 0)]
    price_usd = usd["price"].median() if not usd.empty else None
    price_chg = usd["price_chg"].median() if not usd.empty else None

# ─────────────────────────────── Header ───────────────────────────────
st.markdown(f"""
<div class="hero"><img src="{LOGO_URL}" alt="Bonk logo"><div>
<h1>Bonk (BONK) Markets Analytics</h1>
<p>Spot trading of BONK across centralized and decentralized exchanges: volume, market share, pairs,
order-book liquidity, on-chain pools and daily history.</p></div></div>
<div class="links"><a href="https://www.bonkcoin.com/" target="_blank"><img src="{LOGO_URL}" alt="">Bonk Website</a>
<a href="https://x.com/bonk_inu" target="_blank">𝕏 Bonk on X</a>
<a href="https://www.coingecko.com/en/coins/bonk" target="_blank"><img src="https://www.google.com/s2/favicons?domain=coingecko.com&sz=64" alt="">CoinGecko</a></div>
""", unsafe_allow_html=True)
if data.get("last_updated"):
    st.caption(f"Last updated: {str(data['last_updated'])[:10]}")

# ─────────────────────────────── KPIs ─────────────────────────────────
vol_chg_total = (total_vol / total_prev - 1) * 100 if pd.notna(total_prev) and total_prev > 0 else None
_i2 = int(np.argmin([abs(b - 0.02) for b in bands]))


def _depth2(a):
    return float(a[_i2]) if isinstance(a, list) and _i2 < len(a) and a[_i2] is not None else 0.0


depth_2 = f["depth_bid"].apply(_depth2).sum() + f["depth_ask"].apply(_depth2).sum()

r = st.columns(4)
kpi(r[0], "BONK price (USD)", f"${fmt_price(price_usd)}" if price_usd else "N/A", *change(price_chg, "24h ago"))
kpi(r[1], "Volume (24h)", fmt_usd(total_vol), *change(vol_chg_total, "previous 24h"))
if HAS_PREV and vol_prev7 > 0:
    kpi(r[2], "Volume (7d)", fmt_usd(vol_7d), *change((vol_7d / vol_prev7 - 1) * 100, "previous 7 days"))
else:
    kpi(r[2], "Volume (7d)", fmt_usd(vol_7d), f"{n_days} recorded day(s)")
kpi(r[3], "Avg daily volume (7d)", fmt_usd(vol_7d / n_days), f"Total ÷ {n_days} day(s)")
r = st.columns(4)
kpi(r[0], "Exchanges", f"{f['exchange'].nunique():,}", f"{len(f):,} listed markets")
kpi(r[1], "Unique pairs", f"{f['pair'].nunique():,}", f"Top: {pair_agg['pair'].iloc[0]}")
kpi(r[2], "Top-3 exchange share", f"{ex_agg['share'].head(3).sum():.1f}%", ", ".join(ex_agg["exchange"].head(3)))
kpi(r[3], f"Order-book depth (±{bands[_i2] * 100:g}%)", fmt_usd(depth_2), "Bids + asks, all markets")

def section(title, desc=""):
    """Full-width title card; returns a container for the section's content."""
    st.markdown(f'<div class="sec"><div class="t">{title}</div>'
                f'<div class="d">{desc}</div></div>', unsafe_allow_html=True)
    return st.container()



# ════════════════════════════ Overview ═══════════════════════════════
with section("Market Overview", "Volume and market share by exchange, over time and in the last 7 days"):
    c1, c2 = st.columns([3, 2])
    with c1:
        d = ex_agg.head(TOP_N).sort_values("volume")
        fig = px.bar(d, x="volume", y="exchange", orientation="h", text=d["volume"].map(fmt_usd),
                     color="volume", color_continuous_scale=SCALE, title="Top exchanges by 24h volume")
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(coloraxis_showscale=False, xaxis_title="Volume (USD)")
        logos_on_hbar(fig, d["exchange"].tolist())
        headroom(fig)
        show(fig, 500)
    with c2:
        show(donut(top_with_others(ex_agg.set_index("exchange")["volume"], TOP_GROUPS),
                   "24h market share", ex_colors), 500)

    eh = hist_all.assign(grp=np.where(hist_all["exchange"].isin(ex_top), hist_all["exchange"], "Others"))
    order = ex_top + ["Others"]
    c1, c2 = st.columns(2)
    with c1:
        show(over_time(eh, "grp", "Volume by exchange over time", order, ex_colors))
    with c2:
        show(over_time(eh, "grp", "Exchange share over time", order, ex_colors, normalized=True))

    c1, c2 = st.columns(2)
    with c1:
        d = ex_7d.head(TOP_N).sort_values().rename_axis("exchange").reset_index(name="volume")
        fig = px.bar(d, x="volume", y="exchange", orientation="h", text=d["volume"].map(fmt_usd),
                     color_discrete_sequence=[ORANGE], title="Top exchanges by 7d volume")
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(xaxis_title="Volume (USD)")
        logos_on_hbar(fig, d["exchange"].tolist())
        headroom(fig)
        show(fig, 500)
    with c2:
        show(donut(top_with_others(ex_7d, TOP_GROUPS), "7d market share", ex_colors), 500)

    tm = f[f["volume"] > 0]
    if not tm.empty:
        fig = px.treemap(tm, path=["venue", "exchange", "pair"], values="volume", color="volume",
                         color_continuous_scale=SCALE, title="24h volume treemap (venue → exchange → pair)")
        fig.update_traces(texttemplate="<b>%{label}</b><br>%{value:$,.0f}", textposition="middle center")
        fig.update_layout(coloraxis_showscale=False)
        show(fig, 520)

    if HAS7:
        venue_of = f.drop_duplicates("exchange").set_index("exchange")["venue"]
        t7 = h7.groupby(["exchange", "pair"], as_index=False)["volume"].sum()
        t7 = t7[t7["volume"] > 0].assign(venue=lambda d: d["exchange"].map(venue_of).fillna("Other"))
        fig = px.treemap(t7, path=["venue", "exchange", "pair"], values="volume", color="volume",
                         color_continuous_scale=SCALE, title="7d volume treemap (venue → exchange → pair)")
        fig.update_traces(texttemplate="<b>%{label}</b><br>%{value:$,.0f}", textposition="middle center")
        fig.update_layout(coloraxis_showscale=False)
        show(fig, 520)
    else:
        st.caption("7d charts for treemap, pairs and exchanges appear once at least 2 days are recorded.")

# ════════════════════════════ Exchanges ══════════════════════════════
with section("Exchange Analysis", "Momentum, liquidity map, volume quality and exchange summary"):
    top = ex_agg.head(TOP_N).iloc[::-1]
    names = top["exchange"].tolist()
    c1, c2 = st.columns(2)
    with c1:
        d = top.melt(id_vars="exchange", value_vars=["volume_prev", "volume"], var_name="period", value_name="usd")
        d["period"] = d["period"].map({"volume_prev": "Previous 24h", "volume": "Last 24h"})
        fig = px.bar(d, x="usd", y="exchange", color="period", barmode="group", orientation="h",
                     color_discrete_map={"Previous 24h": YELLOW, "Last 24h": ORANGE},
                     title="Momentum: last vs previous 24h")
        fig.update_layout(xaxis_title="Volume (USD)")
        logos_on_hbar(fig, names)
        show(fig, 520, legend_top=True)
    with c2:
        d = top[top["vol_chg"].notna()].copy()
        if not d.empty:
            d["dir"] = np.where(d["vol_chg"] >= 0, "Increase", "Decrease")
            fig = px.bar(d, x="vol_chg", y="exchange", color="dir", orientation="h",
                         color_discrete_map={"Increase": ORANGE, "Decrease": RED},
                         text=d["vol_chg"].map(lambda v: f"{v:+.1f}%"), title="Volume change by exchange (24h)")
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(showlegend=False, xaxis_title="Change (%)")
            logos_on_hbar(fig, d["exchange"].tolist())
            headroom(fig)
            show(fig, 520)
    if HAS_PREV:
        e7 = pd.DataFrame({"last": ex_7d, "prev": ex_prev7}).fillna(0)
        e7 = e7[(e7["last"] > 0) | (e7["prev"] > 0)].nlargest(TOP_N, "last").iloc[::-1].rename_axis("exchange")
        e7["chg"] = np.where(e7["prev"] > 0, (e7["last"] / e7["prev"] - 1) * 100, np.nan)
        e7 = e7.reset_index()
        c1, c2 = st.columns(2)
        with c1:
            d = e7.melt(id_vars="exchange", value_vars=["prev", "last"], var_name="period", value_name="usd")
            d["period"] = d["period"].map({"prev": "Previous 7d", "last": "Last 7d"})
            fig = px.bar(d, x="usd", y="exchange", color="period", barmode="group", orientation="h",
                         color_discrete_map={"Previous 7d": YELLOW, "Last 7d": ORANGE},
                         title="Momentum: last vs previous 7 days")
            fig.update_layout(xaxis_title="Volume (USD)")
            logos_on_hbar(fig, e7["exchange"].tolist())
            show(fig, 520, legend_top=True)
        with c2:
            d = e7[e7["chg"].notna()].copy()
            if not d.empty:
                d["dir"] = np.where(d["chg"] >= 0, "Increase", "Decrease")
                fig = px.bar(d, x="chg", y="exchange", color="dir", orientation="h",
                             color_discrete_map={"Increase": ORANGE, "Decrease": RED},
                             text=d["chg"].map(lambda v: f"{v:+.1f}%"), title="Volume change by exchange (7d)")
                fig.update_traces(textposition="outside", cliponaxis=False)
                fig.update_layout(showlegend=False, xaxis_title="Change (%)")
                logos_on_hbar(fig, d["exchange"].tolist())
                headroom(fig)
                show(fig, 520)
    c1, c2 = st.columns(2)
    with c1:
        fig = px.scatter(ex_agg[ex_agg["volume"] > 0], x="markets", y="volume", size="volume", color="share",
                         hover_name="exchange", color_continuous_scale=SCALE, size_max=55, log_y=True,
                         title="Liquidity map: markets vs 24h volume")
        fig.update_layout(yaxis_title="Volume (USD, log)", xaxis_title="Listed markets")
        show(fig)
    with c2:
        d = f[f["vol_normalized"].notna()].nlargest(TOP_N, "volume")
        if not d.empty:
            d = d.melt(id_vars="market", value_vars=["volume", "vol_normalized"], var_name="kind", value_name="usd")
            d["kind"] = d["kind"].map({"volume": "Reported", "vol_normalized": "Normalized"})
            fig = px.bar(d, x="market", y="usd", color="kind", barmode="group",
                         color_discrete_map={"Reported": ORANGE, "Normalized": RED},
                         title="Volume quality: reported vs normalized")
            fig.update_layout(xaxis_title=None, yaxis_title="Volume (USD)")
            show(fig, legend_top=True)

    if HAS7:
        s7 = ex_agg[["exchange", "markets"]].assign(volume_7d=ex_agg["exchange"].map(ex_7d).fillna(0))
        s7 = s7[s7["volume_7d"] > 0].assign(share=lambda d: d["volume_7d"] / d["volume_7d"].sum() * 100)
        fig = px.scatter(s7, x="markets", y="volume_7d", size="volume_7d", color="share", hover_name="exchange",
                         color_continuous_scale=SCALE, size_max=55, log_y=True,
                         title="Liquidity map: markets vs 7d volume")
        fig.update_layout(yaxis_title="Volume (USD, log)", xaxis_title="Listed markets")
        show(fig)
    c1, c2 = st.columns(2)
    with c1:
        d = ex_agg.nlargest(TOP_N, "markets").sort_values("markets")
        fig = px.bar(d, x="markets", y="exchange", orientation="h", color="pairs", color_continuous_scale=SCALE,
                     title="Listed markets per exchange (color = unique pairs)")
        fig.update_layout(xaxis_title="Markets")
        logos_on_hbar(fig, d["exchange"].tolist())
        show(fig, 500)
    with c2:
        chg = (hist_all[hist_all["exchange"].isin(ex_top[:6])].groupby(["day", "exchange"])
               .agg(volume=("volume", "sum"), prev=("volume_prev", lambda s: s.sum(min_count=1))).reset_index())
        chg["vol_chg"] = np.where(chg["prev"] > 0, (chg["volume"] / chg["prev"] - 1) * 100, np.nan)
        chg = chg.dropna(subset=["vol_chg"])
        if not chg.empty:
            fig = px.line(chg, x="day", y="vol_chg", color="exchange", markers=True, color_discrete_map=ex_colors,
                          category_orders={"day": sorted(chg["day"].unique()), "exchange": ex_top},
                          title="Volume change over time, 6 largest exchanges")
            fig.add_hline(y=0, line_dash="dash", line_color="gray")
            fig.update_layout(xaxis_title=None, xaxis_type="category", yaxis_title="Change vs previous 24h (%)")
            show(fig, 500, legend_top=True)

    st.subheader("Exchange summary")
    st.dataframe(
        ex_agg.assign(logo=ex_agg["exchange"].map(logo_for), volume_7d=ex_agg["exchange"].map(ex_7d).fillna(0)).rename(columns={
            "logo": "Logo", "exchange": "Exchange", "venue": "Type", "volume": "Volume 24h",
            "volume_prev": "Previous 24h", "volume_7d": "Volume 7d", "vol_chg": "Change %", "markets": "Markets",
            "pairs": "Pairs", "share": "Share %"})[
            ["Logo", "Exchange", "Type", "Volume 24h", "Volume 7d", "Previous 24h", "Change %", "Markets", "Pairs", "Share %"]],
        width="stretch", hide_index=True,
        column_config={
            "Logo": st.column_config.ImageColumn(width="small"),
            "Volume 24h": st.column_config.NumberColumn(format="$%.0f"),
            "Previous 24h": st.column_config.NumberColumn(format="$%.0f"),
            "Volume 7d": st.column_config.NumberColumn(format="$%.0f"),
            "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
            "Share %": st.column_config.ProgressColumn(format="%.2f%%", min_value=0, max_value=100),
        })

# ═════════════════════════════ Pairs ═════════════════════════════════
pair_quote = f[f["quote"] != ""].drop_duplicates("pair").set_index("pair")["quote"].to_dict()


def quote_of(pair):
    if pair in pair_quote:
        return pair_quote[pair]
    parts = [p for p in re.split(r"[/\-_:\s]+", str(pair)) if p]
    return parts[-1] if len(parts) > 1 else "Unknown"


with section("Pair &amp; Quote Currency Analysis", "Top pairs, quote currencies, price moves and pair × exchange heatmaps"):
    c1, c2 = st.columns(2)
    with c1:
        d = pair_agg.head(TOP_N).sort_values("volume")
        fig = px.bar(d, x="volume", y="pair", orientation="h", color="exchanges", color_continuous_scale=SCALE,
                     text=d["volume"].map(fmt_usd), title="Top pairs by 24h volume (color = exchanges)")
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(yaxis_title=None, xaxis_title="Volume (USD)")
        headroom(fig)
        show(fig, 500)
    with c2:
        show(donut(top_with_others(pair_agg.set_index("pair")["volume"], TOP_GROUPS), "24h share by pair"), 500)

    if HAS7:
        p7 = h7.groupby("pair").agg(volume=("volume", "sum"), exchanges=("exchange", "nunique")).reset_index()
        p7 = p7[p7["volume"] > 0]
        c1, c2 = st.columns(2)
        with c1:
            d = p7.nlargest(TOP_N, "volume").sort_values("volume")
            fig = px.bar(d, x="volume", y="pair", orientation="h", color="exchanges", color_continuous_scale=SCALE,
                         text=d["volume"].map(fmt_usd), title="Top pairs by 7d volume (color = exchanges)")
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(yaxis_title=None, xaxis_title="Volume (USD)")
            headroom(fig)
            show(fig, 500)
        with c2:
            show(donut(top_with_others(p7.set_index("pair")["volume"], TOP_GROUPS), "7d share by pair"), 500)

    top_pairs = hist_all.groupby("pair")["volume"].sum().nlargest(TOP_GROUPS).index.tolist()
    ph = hist_all.assign(grp=np.where(hist_all["pair"].isin(top_pairs), hist_all["pair"], "Others"))
    pcolors = {p: PALETTE[i % len(PALETTE)] for i, p in enumerate(top_pairs)} | {"Others": GREY}
    c1, c2 = st.columns(2)
    with c1:
        show(over_time(ph, "grp", "Volume by pair over time", top_pairs + ["Others"], pcolors))
    with c2:
        show(over_time(ph, "grp", "Pair share over time", top_pairs + ["Others"], pcolors, normalized=True))

    c1, c2 = st.columns(2)
    with c1:
        q = f[f["quote"] != ""].groupby("quote")["volume"].sum()
        if q.sum() > 0:
            show(donut(top_with_others(q, TOP_GROUPS), "24h volume by quote currency"))
    with c2:
        q7 = h7.assign(quote=h7["pair"].map(quote_of)).groupby("quote")["volume"].sum()
        if q7.sum() > 0:
            show(donut(top_with_others(q7, TOP_GROUPS), "7d volume by quote currency"))

    d = (hist_all.groupby("pair")["volume"].sum().nlargest(TOP_N).sort_values()
         .rename_axis("pair").reset_index(name="volume"))
    fig = px.bar(d, x="volume", y="pair", orientation="h", text=d["volume"].map(fmt_usd),
                 color_discrete_sequence=[ORANGE], title="Total volume by pair (all recorded days)")
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(yaxis_title=None, xaxis_title="Volume (USD)")
    headroom(fig)
    show(fig, 480)

    d = f[(f["volume"] > 0) & f["price_chg"].notna()].nlargest(20, "volume").sort_values("price_chg")
    if not d.empty:
        d = d.assign(dir=np.where(d["price_chg"] >= 0, "Up", "Down"))
        fig = px.bar(d, x="price_chg", y="market", orientation="h", color="dir",
                     color_discrete_map={"Up": ORANGE, "Down": RED},
                     text=d["price_chg"].map(lambda v: f"{v:+.2f}%"),
                     title="24h price change, 20 largest markets")
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(yaxis=dict(title=None, categoryorder="array", categoryarray=d["market"].tolist()),
                          xaxis_title="Change (%)", showlegend=False)
        headroom(fig)
        show(fig, 560)
        st.caption("Price changes are measured in each market's own quote currency.")

    hm = f.pivot_table(index="pair", columns="exchange", values="volume", aggfunc="sum", fill_value=0)
    hm = hm.reindex(index=pair_agg["pair"].head(TOP_N), columns=ex_agg["exchange"].head(TOP_N)).fillna(0)
    fig = px.imshow(np.log10(hm.where(hm > 0)), aspect="auto", color_continuous_scale=SCALE,
                    labels=dict(color="log10(USD)"), title="Pair × exchange heatmap (24h, log10)")
    show(fig, 500)

    if HAS7:
        hm7 = h7.pivot_table(index="pair", columns="exchange", values="volume", aggfunc="sum", fill_value=0)
        hm7 = hm7.reindex(index=hm7.sum(axis=1).nlargest(TOP_N).index,
                          columns=hm7.sum(axis=0).nlargest(TOP_N).index).fillna(0)
        fig = px.imshow(np.log10(hm7.where(hm7 > 0)), aspect="auto", color_continuous_scale=SCALE,
                        labels=dict(color="log10(USD)"), title="Pair × exchange heatmap (7d, log10)")
        show(fig, 500)

    st.subheader("Pair summary")
    st.dataframe(
        pair_agg.rename(columns={"pair": "Pair", "volume": "Volume 24h", "volume_7d": "Volume 7d",
                                 "exchanges": "Exchanges", "share": "Share 24h %", "share_7d": "Share 7d %"})[
            ["Pair", "Volume 24h", "Volume 7d", "Exchanges", "Share 24h %", "Share 7d %"]],
        width="stretch", hide_index=True,
        column_config={
            "Volume 24h": st.column_config.NumberColumn(format="$%.0f"),
            "Volume 7d": st.column_config.NumberColumn(format="$%.0f"),
            "Share 24h %": st.column_config.ProgressColumn(format="%.2f%%", min_value=0, max_value=100),
            "Share 7d %": st.column_config.ProgressColumn(format="%.2f%%", min_value=0, max_value=100),
        })

# ═════════════════════════════ Liquidity ═════════════════════════════
with section("Liquidity &amp; Order Book Depth", "Resting orders near the market price and bid-ask spreads"):
    band = st.select_slider("Depth band (distance from price)", options=bands,
                            value=0.02 if 0.02 in bands else bands[len(bands) // 2],
                            format_func=lambda b: f"±{b * 100:g}%")
    idx = int(np.argmin([abs(b - band) for b in bands]))

    def depth_at(a):
        return float(a[idx]) if isinstance(a, list) and idx < len(a) and a[idx] is not None else np.nan

    f["bid_depth"] = f["depth_bid"].apply(depth_at)
    f["ask_depth"] = f["depth_ask"].apply(depth_at)
    f["depth_total"] = f["bid_depth"].fillna(0) + f["ask_depth"].fillna(0)

    c1, c2 = st.columns(2)
    with c1:
        dd = f[f["depth_total"] > 0].nlargest(TOP_N, "depth_total").sort_values("depth_total")
        if not dd.empty:
            m = dd.melt(id_vars="market", value_vars=["bid_depth", "ask_depth"], var_name="side", value_name="usd")
            m["side"] = m["side"].map({"bid_depth": "Bids", "ask_depth": "Asks"})
            fig = px.bar(m, x="usd", y="market", color="side", barmode="group", orientation="h",
                         color_discrete_map={"Bids": YELLOW, "Asks": RED},
                         category_orders={"market": dd["market"].tolist()[::-1]},
                         title=f"Deepest order books within ±{band * 100:g}%")
            fig.update_layout(yaxis_title=None, xaxis_title="Depth (USD)")
            show(fig, 540, legend_top=True)
        else:
            st.info("No order-book depth is available for this band.")
    with c2:
        sp = f[f["spread_pct"].notna() & (f["volume"] > 0)].nlargest(20, "volume").sort_values("spread_pct")
        if not sp.empty:
            fig = px.bar(sp, x="spread_pct", y="market", orientation="h", color_discrete_sequence=[ORANGE],
                         text=sp["spread_pct"].map(lambda v: f"{v:.3f}%"),
                         title="Bid-ask spread, 20 largest markets")
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(yaxis_title=None, xaxis_title="Spread (%)")
            headroom(fig)
            show(fig, 540)
    st.caption("Depth is the USD value of resting bids and asks within the selected distance from the market price.")

# ═════════════════════════════ On-chain ══════════════════════════════
with section("On-chain Pools &amp; Contracts", "Official BONK addresses and DEX pools across chains"):
    st.subheader("Official token addresses")
    st.caption("BONK is native to Solana. Versions on other chains are bridged representations.")
    st.dataframe(
        pd.DataFrame([{"Chain": c, "Type": v[3], "Address": v[1], "Explorer": v[2].format(v[1])}
                      for c, v in CONTRACTS.items()]),
        width="stretch", hide_index=True,
        column_config={"Explorer": st.column_config.LinkColumn(display_text="Open ↗")})

    pools, failed = fetch_pools()
    if failed:
        st.warning(f"DexScreener request failed for: {', '.join(failed)}")
    if not pools.empty:
        min_liq = st.number_input("Minimum pool liquidity (USD)", min_value=0, value=10_000, step=5_000)
        pools = pools[pools["liquidity"].fillna(0) >= min_liq].copy()
    if pools.empty:
        st.info("No on-chain pools to show.")
    else:
        pools[["volume", "liquidity", "buys", "sells"]] = pools[["volume", "liquidity", "buys", "sells"]].fillna(0)
        r = st.columns(4)
        kpi(r[0], "Pool liquidity", fmt_usd(pools["liquidity"].sum()), "Both sides of each pool")
        kpi(r[1], "Pool volume (24h)", fmt_usd(pools["volume"].sum()), f"{len(pools)} pools")
        kpi(r[2], "Chains with pools", f"{pools['chain'].nunique()}", f"of {len(CONTRACTS)} tracked")
        kpi(r[3], "Buys / sells (24h)", f"{int(pools['buys'].sum()):,} / {int(pools['sells'].sum()):,}", "Transactions")
        chain_colors = {c: PALETTE[i] for i, c in enumerate(CONTRACTS)}
        c1, c2 = st.columns(2)
        for col, key, title in ((c1, "liquidity", "Liquidity by chain"), (c2, "volume", "24h DEX volume by chain")):
            s = pools.groupby("chain")[key].sum().sort_values(ascending=False)
            if s.sum() > 0:
                with col:
                    show(donut(s, title, chain_colors))
        d = (pools.assign(name=pools["dex"] + " · " + pools["chain"])
             .groupby("name", as_index=False)["volume"].sum().nlargest(TOP_N, "volume").sort_values("volume"))
        fig = px.bar(d, x="volume", y="name", orientation="h", text=d["volume"].map(fmt_usd),
                     color_discrete_sequence=[ORANGE], title="Top DEXs by 24h volume")
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_layout(yaxis_title=None, xaxis_title="Volume (USD)")
        headroom(fig)
        show(fig, 500)
        t = pools.sort_values("volume", ascending=False).copy()
        t["price_usd"] = t["price_usd"].map(fmt_price)
        st.dataframe(t, width="stretch", hide_index=True, column_config={
            "chain": "Chain", "dex": "DEX", "pair": "Pair", "price_usd": "Price (USD)", "buys": "Buys",
            "sells": "Sells", "price_chg": st.column_config.NumberColumn("Price Δ 24h", format="%+.2f%%"),
            "volume": st.column_config.NumberColumn("Volume 24h", format="$%.0f"),
            "liquidity": st.column_config.NumberColumn("Liquidity", format="$%.0f"),
            "url": st.column_config.LinkColumn("Pool", display_text="Open ↗")})
    st.caption("Source: DexScreener, which returns a limited set of pools per token and chain. These figures are "
               "kept separate from the exchange totals above to avoid double counting.")

# ═══════════════════════════ All Markets ═════════════════════════════
with section("All Markets", "Every listed market with price, volume, depth and fees"):
    bl = f"±{band * 100:g}%"
    t = f.sort_values("volume", ascending=False).copy()
    t["logo"] = t["exchange"].map(logo_for)
    t["price_q"] = [f"{fmt_price(p)} {q}" for p, q in zip(t["price"], t["quote"])]
    t["vol_status"] = t["vol_status"].fillna("—")
    cols = {"logo": "Logo", "exchange": "Exchange", "pair": "Pair", "venue": "Type", "price_q": "Price (quote)",
            "price_chg": "Price Δ %", "volume": "Volume 24h", "vol_chg": "Volume Δ %", "share": "Share %",
            "vol_normalized": "Normalized volume", "vol_status": "Volume status", "spread_pct": "Spread %",
            "bid_depth": f"Bid depth {bl}", "ask_depth": f"Ask depth {bl}", "maker_fee": "Maker fee %",
            "taker_fee": "Taker fee %", "pair_url": "Trade"}
    t = t.rename(columns=cols)[list(cols.values())]
    money = ["Volume 24h", "Normalized volume", f"Bid depth {bl}", f"Ask depth {bl}"]
    st.dataframe(t, width="stretch", hide_index=True, height=600, column_config={
        "Logo": st.column_config.ImageColumn(width="small"),
        "Trade": st.column_config.LinkColumn(display_text="Open ↗"),
        "Share %": st.column_config.ProgressColumn(format="%.2f%%", min_value=0, max_value=100),
        "Spread %": st.column_config.NumberColumn(format="%.3f%%"),
        "Price Δ %": st.column_config.NumberColumn(format="%+.2f%%"),
        "Volume Δ %": st.column_config.NumberColumn(format="%+.2f%%"),
        **{m: st.column_config.NumberColumn(format="$%.0f") for m in money},
    })
    st.download_button("⬇️ Download markets (CSV)", t.drop(columns=["Logo"]).to_csv(index=False).encode("utf-8"),
                       file_name="bonk_markets.csv", mime="text/csv")

# ═══════════════════════════ Footer ══════════════════════════════════
st.divider()
with st.expander("Metric glossary"):
    st.markdown("""
- **Volume (24h):** Sum of reported 24h spot volume (USD) across all BONK markets in DefiLlama.
- **Volume (7d):** Sum of daily 24h snapshots over the last 7 recorded days (fewer if less history exists).
- **DEX share:** Part of 24h volume traded on decentralized exchanges.
- **Normalized volume:** The API's adjusted volume (`nvol`); a large gap to reported volume deserves caution.
- **Bid-ask spread:** (Best ask − best bid) ÷ mid price.
- **Order book depth:** USD value of resting orders within ±% of the market price.
- **Pool liquidity:** USD value of assets in on-chain pools, both sides.
""")

st.markdown(f"""
<div style="background:#fff4e6; border-left:5px solid {ORANGE}; border-radius:12px; padding:14px 18px; margin:14px 0;">
<b>Support our work.</b> Maintaining this dashboard, recording daily snapshots and building new analytics takes
continuous effort. If you find it valuable, we would greatly appreciate your support, whether financial, through
feedback, or by sharing it with others.</div>
<div style="display:flex; align-items:center; gap:10px; margin-bottom:12px;">
<img src="https://pbs.twimg.com/profile_images/2060406047391559681/sA9zPNKM_400x400.jpg" style="width:25px; height:25px; border-radius:50%;">
<span>Built by: <a href="https://x.com/0xeman_raz" target="_blank">Eman Raz</a></span></div>
<div style="background:#f5f5f4; border-left:5px solid #a8a29e; border-radius:10px; padding:12px; font-size:15px;">
🎁 <b>Support / Tips:</b><br>
<b>EVM:</b> <code>0x621bd661e3d57da1c8237209824827f1027abf62</code><br>
<b>Solana:</b> <code>5jgXpaVEoBsvVWseMts983PaDoDUNTzrJFfwhQLUGhsg</code></div>
""", unsafe_allow_html=True)
