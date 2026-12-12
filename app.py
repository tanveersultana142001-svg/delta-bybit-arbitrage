import re
from datetime import datetime
import requests
import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="BTC • ETH Arbitrage", page_icon="📊", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1rem; padding-bottom: 2rem; max-width: 1500px;}
[data-testid="stMetric"] {background:#102c22; border:1px solid #20543e; padding:10px 12px; border-radius:12px;}
div[data-testid="stDataFrame"] {border:1px solid #254b3b; border-radius:10px;}
.small-muted {color:#9ca3af;font-size:12px;}
.signal {color:#75d99b;font-weight:700;}
@media (max-width: 700px) {
 .block-container {padding-left:0.7rem;padding-right:0.7rem;}
 h1 {font-size:1.45rem !important;}
}
</style>
""", unsafe_allow_html=True)

DELTA_BASE = "https://api.india.delta.exchange"
BYBIT_BASE = "https://api.bybit.com"

def api_get(url, params=None):
    r = requests.get(url, params=params, timeout=12, headers={"User-Agent":"MobileOptionsScanner/1.0"})
    r.raise_for_status()
    return r.json()

def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None

def parse_delta_symbol(symbol):
    # Expected Delta option ticker convention: C-BTC-<strike>-<ddmmyy> / P-ETH-...
    m = re.match(r"^([CP])-(BTC|ETH)-([0-9.]+)-(\d{6})$", str(symbol).upper())
    if not m:
        return None
    cp, asset, strike, exp = m.groups()
    try:
        expiry = datetime.strptime(exp, "%d%m%y").date().isoformat()
    except ValueError:
        return None
    return asset, cp, float(strike), expiry

def get_delta():
    payload = api_get(f"{DELTA_BASE}/v2/tickers")
    items = payload.get("result", []) if isinstance(payload, dict) else []
    rows=[]
    for x in items:
        symbol=x.get("symbol") or x.get("product_symbol") or ""
        parsed=parse_delta_symbol(symbol)
        if not parsed:
            continue
        asset,cp,strike,expiry=parsed
        q=x.get("quotes") or {}
        bid=fnum(x.get("best_bid", q.get("best_bid", q.get("bid"))))
        ask=fnum(x.get("best_ask", q.get("best_ask", q.get("ask"))))
        rows.append({"asset":asset,"cp":cp,"strike":strike,"expiry":expiry,
                     "delta_symbol":symbol,"delta_bid":bid,"delta_ask":ask})
    return rows

def get_bybit():
    rows=[]
    for asset in ("BTC","ETH"):
        # Bybit v5 public option instruments and ticker data.
        inst=api_get(f"{BYBIT_BASE}/v5/market/instruments-info",
                     {"category":"option","baseCoin":asset,"limit":1000})
        instruments=inst.get("result",{}).get("list",[])
        for it in instruments:
            symbol=it.get("symbol","")
            m=re.match(r"^(BTC|ETH)-(\d{1,2}[A-Z]{3}\d{2})-([0-9.]+)-([CP])$",symbol)
            if not m:
                continue
            a,exp_txt,strike,cp=m.groups()
            try:
                expiry=datetime.strptime(exp_txt,"%d%b%y").date().isoformat()
            except ValueError:
                continue
            rows.append({"asset":a,"cp":cp,"strike":float(strike),"expiry":expiry,
                         "bybit_symbol":symbol})
    if not rows:
        return rows
    # Fetch option tickers once per asset and map by symbol.
    ticker_map={}
    for asset in ("BTC","ETH"):
        tick=api_get(f"{BYBIT_BASE}/v5/market/tickers",{"category":"option","baseCoin":asset})
        for t in tick.get("result",{}).get("list",[]):
            ticker_map[t.get("symbol")]=t
    for row in rows:
        t=ticker_map.get(row["bybit_symbol"],{})
        row["bybit_bid"]=fnum(t.get("bid1Price"))
        row["bybit_ask"]=fnum(t.get("ask1Price"))
    return rows

st.title("📊 BTC • ETH Arbitrage Scanner")
st.caption("Delta Exchange India × Bybit | Mobile-friendly dashboard | Paper trading only")

with st.sidebar:
    st.subheader("Scanner Settings")
    usdt_inr=st.number_input("USDT → INR rate (manual)",min_value=1.0,value=90.0,step=0.5)
    delta_fee=st.number_input("Delta fee % (estimate)",min_value=0.0,value=0.05,step=0.01)
    bybit_fee=st.number_input("Bybit fee % (estimate)",min_value=0.0,value=0.03,step=0.01)
    capital=st.number_input("Capital reference (₹)",min_value=1000,value=25000,step=1000)
    refresh=st.selectbox("Refresh seconds",[5,10,15,30],index=1)
    st.caption("Fee inputs are placeholders. Enter the actual fee rates from your accounts.")

st_autorefresh(interval=refresh*1000,key="refresh")

a,b,c=st.columns(3)
a.metric("Capital reference",f"₹{capital:,.0f}")
b.metric("Assets","BTC + ETH")
c.metric("Mode","PAPER ONLY")

try:
    with st.spinner("Loading public option market data..."):
        drows=get_delta()
        brows=get_bybit()
    d=pd.DataFrame(drows); y=pd.DataFrame(brows)
    st.markdown("#### Exchange connectivity")
    x1,x2=st.columns(2)
    x1.success(f"Delta India response received • {len(drows)} parsed BTC/ETH contracts")
    x2.success(f"Bybit response received • {len(brows)} parsed BTC/ETH contracts")
    if d.empty or y.empty:
        st.warning("API response mila, lekin expected option symbols parse nahi hue. Exchange response format ko verify/adapt karna hoga.")
        matches=pd.DataFrame()
    else:
        matches=d.merge(y,on=["asset","cp","strike","expiry"],how="inner")
    st.markdown("#### Matched options")
    if matches.empty:
        st.info("Abhi exact same Asset + Expiry + Strike + Call/Put match nahi mila. Ye normal ho sakta hai agar exchanges ki listed expiries/strikes alag hon.")
    else:
        # Bybit option quote is USDT; Delta India quote denomination and multiplier must be verified before net edge.
        matches["bybit_bid_inr"]=matches["bybit_bid"]*usdt_inr
        matches["bybit_ask_inr"]=matches["bybit_ask"]*usdt_inr
        def calc(r):
            opts=[]
            if pd.notna(r.delta_ask) and pd.notna(r.bybit_bid_inr):
                gross=r.bybit_bid_inr-r.delta_ask
                fee=abs(r.delta_ask)*delta_fee/100+abs(r.bybit_bid_inr)*bybit_fee/100
                opts.append(("Buy Delta / Sell Bybit",gross,gross-fee))
            if pd.notna(r.bybit_ask_inr) and pd.notna(r.delta_bid):
                gross=r.delta_bid-r.bybit_ask_inr
                fee=abs(r.bybit_ask_inr)*bybit_fee/100+abs(r.delta_bid)*delta_fee/100
                opts.append(("Buy Bybit / Sell Delta",gross,gross-fee))
            if not opts: return pd.Series(["—",None,None,None])
            best=max(opts,key=lambda z:z[2])
            return pd.Series([best[0],best[1],best[2], "REVIEW" if best[2]>0 else "NO EDGE"])
        matches[["Buy on","Diff ₹","Indicative Net ₹","Signal"]]=matches.apply(calc,axis=1)
        matches["Diff %"]=matches.apply(lambda r: (r["Diff ₹"]/r["delta_ask"]*100) if pd.notna(r["Diff ₹"]) and r["delta_ask"] else None,axis=1)
        view=matches.rename(columns={"asset":"Asset","expiry":"Expiry","strike":"Strike","cp":"C/P",
                    "delta_bid":"Delta bid","delta_ask":"Delta ask","bybit_bid":"Bybit bid","bybit_ask":"Bybit ask"})
        cols=["Asset","Expiry","Strike","C/P","Delta bid","Delta ask","Bybit bid","Bybit ask","Buy on","Diff ₹","Diff %","Indicative Net ₹","Signal"]
        view=view.sort_values("Indicative Net ₹",ascending=False,na_position="last")
        st.dataframe(view[cols],use_container_width=True,hide_index=True)
        st.warning("IMPORTANT: Net is only an indicative screening estimate. Delta India and Bybit contract multipliers, premium units, settlement, lot size, margin, taxes, actual fees, FX and order-book depth are NOT yet verified. Do not trade from this signal.")
        st.download_button("Download matched rows CSV",view[cols].to_csv(index=False).encode(), "arbitrage_matches.csv","text/csv")
except Exception as e:
    st.error(f"Market data load failed: {e}")
    st.info("This can be due to API/network limits or an exchange response format change. No fake/demo quotes are shown.")

st.markdown("---")
st.subheader("Paper Trading")
st.caption("Record observations manually; this version does not send orders or claim filled trades.")
if "paper" not in st.session_state: st.session_state.paper=[]
if st.button("Add a paper note"):
    st.session_state.paper.append({"time":datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                   "note":"Opportunity observed — execution not simulated"})
if st.session_state.paper:
    st.dataframe(pd.DataFrame(st.session_state.paper),use_container_width=True,hide_index=True)
st.caption("V1 dashboard. Live API parsing and contract economics must be validated before using any displayed spread as an arbitrage opportunity.")
