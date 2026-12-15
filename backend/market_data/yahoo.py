"""Yahoo Finance 5-minute bars for NSE stocks (free, unofficial, can lag)."""
import json
import time as _time
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple
from datetime import datetime, timedelta

Bar = namedtuple("Bar", "t o h l c v")  # t = naive IST datetime of the bar start
IST = timedelta(hours=5, minutes=30)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


class DataError(Exception):
    pass


def yahoo_url(symbol, rng, host="query1"):
    sym = urllib.parse.quote(symbol, safe="-")
    return f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}.NS?range={rng}&interval=5m"


def parse_chart(doc):
    result = ((doc or {}).get("chart") or {}).get("result") or []
    if not result:
        err = ((doc or {}).get("chart") or {}).get("error")
        raise DataError(f"no chart result: {err}")
    r = result[0]
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    bars = []
    for i, ts in enumerate(r.get("timestamp") or []):
        o, h, l, c = (q.get(k, [None] * (i + 1))[i] for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0 or h < l:
            continue  # Yahoo leaves some NSE bars empty or zeroed: never a price
        t = datetime.utcfromtimestamp(ts) + IST
        if t.second or t.minute % 5:
            continue  # the live tick, off the 5-minute grid
        v = (q.get("volume") or [None] * (i + 1))[i] or 0
        bars.append(Bar(t, float(o), float(h), float(l), float(c), int(v)))
    return bars


def completed(bars, now_ist):
    return [b for b in bars if b.t + timedelta(minutes=5) <= now_ist]


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_bars(symbol, rng="1d", timeout=10):
    last = None
    for host, wait in (("query1", 0), ("query2", 0), ("query2", 5)):
        if wait:
            _time.sleep(wait)
        try:
            return parse_chart(_get(yahoo_url(symbol, rng, host), timeout))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code != 429 and e.code < 500:
                break
        except DataError:
            raise
        except Exception as e:  # network, JSON
            last = f"{type(e).__name__}: {e}"
    raise DataError(f"{symbol}: {last}")
