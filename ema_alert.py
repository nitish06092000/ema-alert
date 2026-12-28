import os, time, requests, pandas as pd

SYMBOLS = (os.getenv("SYMBOLS") or "BTCUSD").split(",")
BASE = os.getenv("DELTA_BASE") or "https://api.india.delta.exchange"
PHONE = os.environ["WA_PHONE"]
APIKEY = os.environ["WA_APIKEY"]

def whatsapp(text):
    requests.get("https://api.callmebot.com/whatsapp.php",
                 params={"phone": PHONE, "text": text, "apikey": APIKEY},
                 timeout=20)

def check(sym):
    now = int(time.time())
    res = requests.get(f"{BASE}/v2/history/candles", params={
        "symbol": sym, "resolution": "1h",
        "start": now - 300 * 3600, "end": now}, timeout=20).json()["result"]
    df = pd.DataFrame(res).sort_values("time").reset_index(drop=True)
    df = df[df["time"] + 3600 <= now]
    df["ema"] = df["close"].ewm(span=50, adjust=False).mean()
    P, A, B = df.iloc[-3], df.iloc[-2], df.iloc[-1]

    if P.close < P.ema and A.close > A.ema and B.low > B.ema:
        whatsapp(f"{sym} 1H: 50 EMA UPAR break + confirm. Close {B.close}")
    elif P.close > P.ema and A.close < A.ema and B.high < B.ema:
   
    whatsapp(f"{sym} 1H: 50 EMA NEECHE break + confirm. Close {B.close}")

if os.getenv("TEST_MSG"):
    whatsapp("Test: EMA alert bot chal raha hai")

for s in SYMBOLS:
    try:
        check(s.strip())
    except Exception as e:
        print(s, "error:", e)
