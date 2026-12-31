import os, json, time, requests, pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

SYMBOLS = [s.strip() for s in (os.getenv("SYMBOLS") or "BTCUSD").split(",") if s.strip()]
BASE = os.getenv("DELTA_BASE") or "https://api.india.delta.exchange"
TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT_ID"]
HEARTBEAT = (os.getenv("HEARTBEAT") or "on").lower() == "on"
STATE_FILE = "state.json"
IST = ZoneInfo("Asia/Kolkata")

TF = "5m"        # candle timeframe
TF_SEC = 300     # 5 minute = 300 second
EMA_LEN = 200    # kaunsi EMA
CANDLES = 1000   # kitni candles laani hain (EMA settle hone ke liye)

def notify(text, silent=False):
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      data={"chat_id": CHAT, "text": text,
                            "disable_notification": "true" if silent else "false"},
                      timeout=20)
    r.raise_for_status()

def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)

def check(sym, state):
    now = int(time.time())
    res = requests.get(f"{BASE}/v2/history/candles", params={
        "symbol": sym, "resolution": TF,
        "start": now - CANDLES * TF_SEC, "end": now}, timeout=20).json()["result"]
    df = pd.DataFrame(res).sort_values("time").reset_index(drop=True)
    df = df[df["time"] + TF_SEC <= now]
    if len(df) < EMA_LEN + 20:
        return False
    df["ema"] = df["close"].ewm(span=EMA_LEN, adjust=False).mean()
    P, A, B = df.iloc[-3], df.iloc[-2], df.iloc[-1]

    if P.close < P.ema and A.close > A.ema and B.low > B.ema:
        signal = "UP"
    elif P.close > P.ema and A.close < A.ema and B.high < B.ema:
        signal = "DOWN"
    else:
        return False

    key = f"{signal}:{int(B.time)}"
    if state.get(sym) == key:
        return False

    closed_at = datetime.fromtimestamp(int(B.time) + TF_SEC, IST).strftime("%d %b, %H:%M")
    if signal == "UP":
        msg = (f"🟢 {sym} (5M)\n"
               f"200 EMA UPAR break confirm hua\n\n"
               f"✅ Upar ka trade (LONG) le sakte ho\n\n"
               f"Close: {B.close}\n200 EMA: {B.ema:.2f}\n"
               f"Confirm candle low: {B.low}\nCandle close: {closed_at} IST")
    else:
        msg = (f"🔴 {sym} (5M)\n"
               f"200 EMA NEECHE break confirm hua\n\n"
               f"✅ Neeche ka trade (SHORT) le sakte ho\n\n"
               f"Close: {B.close}\n200 EMA: {B.ema:.2f}\n"
               f"Confirm candle high: {B.high}\nCandle close: {closed_at} IST")
    notify(msg)
    state[sym] = key
    return True

state = load_state()
alert_sent = False

if os.getenv("TEST_MSG"):
    notify("Test: EMA alert bot chal raha hai")

try:
    for s in SYMBOLS:
        try:
            if check(s, state):
                alert_sent = True
        except Exception as e:
            print(s, "error:", e)
finally:
    save_state(state)

if HEARTBEAT and not alert_sent:
    notify(".....", silent=True)
