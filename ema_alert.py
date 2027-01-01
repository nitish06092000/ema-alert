import os, json, time, requests, pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo

SYMBOLS = [s.strip() for s in (os.getenv("SYMBOLS") or "BTCUSD").split(",") if s.strip()]
BASE = os.getenv("DELTA_BASE") or "https://api.india.delta.exchange"
TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT_ID"]
HEARTBEAT = (os.getenv("HEARTBEAT") or "off").lower() == "on"
STATE_FILE = "state.json"
IST = ZoneInfo("Asia/Kolkata")

TF = "5m"        # candle timeframe
TF_SEC = 300     # 5 minute = 300 second
MA_LEN = 200     # chart wali MA ki length
CANDLES = 1000   # kitni candles laani hain

BREAK_COLOR = True      # break wali candle ka rang bhi check ho (upar = green, neeche = red)
CONFIRM_LEVEL = "high"  # "high": 2nd candle break candle ki high/low ke paar close ho
                        # "close": 2nd candle sirf break candle ke close ke paar close ho
FULL_CANDLE = False     # True: 2nd candle ki poori body+wick MA ke ek taraf ho (low > MA / high < MA)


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


def hhmm(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%d %b, %H:%M")


def green(c):
    return c.close > c.open


def red(c):
    return c.close < c.open


def up_level(A):
    return A.high if CONFIRM_LEVEL == "high" else A.close


def down_level(A):
    return A.low if CONFIRM_LEVEL == "high" else A.close


def check(sym, state):
    now = int(time.time())
    res = requests.get(f"{BASE}/v2/history/candles", params={
        "symbol": sym, "resolution": TF,
        "start": now - CANDLES * TF_SEC, "end": now}, timeout=20).json()["result"]
    df = pd.DataFrame(res).sort_values("time").reset_index(drop=True)
    df = df[df["time"] + TF_SEC <= now].reset_index(drop=True)
    if len(df) < MA_LEN + 20:
        return False
    df["ma"] = df["close"].rolling(MA_LEN).mean()
    sent = False

    # ---------- Stage 1: pehli candle ne 200 MA break kiya ----------
    prev, last = df.iloc[-2], df.iloc[-1]
    brk = None
    if prev.close < prev.ma and last.close > last.ma and (green(last) or not BREAK_COLOR):
        brk = "UP"
    elif prev.close > prev.ma and last.close < last.ma and (red(last) or not BREAK_COLOR):
        brk = "DOWN"
    if brk:
        bkey = f"{brk}:{int(last.time)}"
        if state.get(f"{sym}|break") != bkey:
            brk_close = hhmm(int(last.time) + TF_SEC)
            nxt_close = hhmm(int(last.time) + 2 * TF_SEC)
            lvl_name = "high" if CONFIRM_LEVEL == "high" else "close"
            if brk == "UP":
                lvl = up_level(last)
                msg = (f"🟡 {sym} (5M)\n"
                       f"🟢 200 MA UPAR break hua\n\n"
                       f"⏳ Waiting for the second candle clear confirmation break\n\n"
                       f"Confirm tab hoga jab agli candle:\n"
                       f"• green ho\n"
                       f"• break candle ki {lvl_name} ({lvl}) ke upar close ho\n"
                       f"• 200 MA ke upar close ho\n\n"
                       f"Close: {last.close}\n200 MA: {last.ma:.2f}\n"
                       f"Break candle close: {brk_close} IST\n"
                       f"Agli candle close: {nxt_close} IST")
            else:
                lvl = down_level(last)
                msg = (f"🟡 {sym} (5M)\n"
                       f"🔴 200 MA NEECHE break hua\n\n"
                       f"⏳ Waiting for the second candle clear confirmation break\n\n"
                       f"Confirm tab hoga jab agli candle:\n"
                       f"• red ho\n"
                       f"• break candle ki {'low' if CONFIRM_LEVEL == 'high' else 'close'} ({lvl}) ke neeche close ho\n"
                       f"• 200 MA ke neeche close ho\n\n"
                       f"Close: {last.close}\n200 MA: {last.ma:.2f}\n"
                       f"Break candle close: {brk_close} IST\n"
                       f"Agli candle close: {nxt_close} IST")
            notify(msg)
            state[f"{sym}|break"] = bkey
            sent = True

    # ---------- Stage 2: doosri candle ne confirm kiya ----------
    P, A, B = df.iloc[-3], df.iloc[-2], df.iloc[-1]
    signal = None
    if (P.close < P.ma and A.close > A.ma and (green(A) or not BREAK_COLOR)
            and green(B) and B.close > up_level(A) and B.close > B.ma
            and (B.low > B.ma or not FULL_CANDLE)):
        signal = "UP"
    elif (P.close > P.ma and A.close < A.ma and (red(A) or not BREAK_COLOR)
            and red(B) and B.close < down_level(A) and B.close < B.ma
            and (B.high < B.ma or not FULL_CANDLE)):
        signal = "DOWN"
    if signal:
        key = f"{signal}:{int(B.time)}"
        if state.get(sym) != key:
            closed_at = hhmm(int(B.time) + TF_SEC)
            if signal == "UP":
                msg = (f"🟢 {sym} (5M)\n"
                       f"200 MA UPAR break CONFIRM hua\n\n"
                       f"✅ Upar ka trade (LONG) le sakte ho\n"
                       f"(2nd candle green, break candle ke upar band, 200 MA ke upar)\n\n"
                       f"Close: {B.close}\n200 MA: {B.ma:.2f}\n"
                       f"Break candle high: {A.high}\n"
                       f"Confirm candle low: {B.low}\nCandle close: {closed_at} IST")
            else:
                msg = (f"🔴 {sym} (5M)\n"
                       f"200 MA NEECHE break CONFIRM hua\n\n"
                       f"✅ Neeche ka trade (SHORT) le sakte ho\n"
                       f"(2nd candle red, break candle ke neeche band, 200 MA ke neeche)\n\n"
                       f"Close: {B.close}\n200 MA: {B.ma:.2f}\n"
                       f"Break candle low: {A.low}\n"
                       f"Confirm candle high: {B.high}\nCandle close: {closed_at} IST")
            notify(msg)
            state[sym] = key
            sent = True
    return sent


state = load_state()
alert_sent = False

if os.getenv("TEST_MSG"):
    notify("Test: MA alert bot chal raha hai")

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
