"""拉取公开数据，算成一张带日期和来源的证据表。模型只看这张表，不自己算数。"""
import json
import math
import statistics
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
ASSETS = {
    "AAVE": "aave", "UNI": "uniswap", "LDO": "lido", "CRV": "curve-finance",
    "PENDLE": "pendle", "CAKE": "pancakeswap", "COMP": "compound-finance", "JUP": "jupiter",
}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-committee"}), timeout=30) as r:
        return json.load(r)


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def closes(symbol, as_of):
    rows = get(f"https://data-api.binance.vision/api/v3/klines?symbol={symbol}USDT&interval=1d&limit=400")
    rows = [(day(r[0] / 1000), float(r[4]), float(r[7])) for r in rows]
    return [r for r in rows if r[0] <= as_of]


def series(points, as_of):
    """日期 -> 数值。按日期取数，来源停更时不会拿旧数据顶替。"""
    return {day(int(t)): v for t, v in points if day(int(t)) <= as_of}


def window(s, end, days, skip=0):
    """截至 end 往前数第 skip 天起的 days 天合计；缺天太多就返回 None。"""
    last = date.fromisoformat(end) - timedelta(days=skip)
    got = [s[d] for i in range(days) if (d := (last - timedelta(days=i)).isoformat()) in s]
    return sum(got) if len(got) >= days * 0.9 else None


def rounded(v):
    return None if v is None else round(v)


def pct(new, old):
    return round((new / old - 1) * 100, 1)


def evidence(symbol, slug, btc, as_of):
    px = closes(symbol, as_of)
    p = [r[1] for r in px]
    ret = [math.log(a / b) for a, b in zip(p[1:], p)]
    b = [r[1] for r in btc]
    bret = [math.log(x / y) for x, y in zip(b[1:], b)]
    peak = drawdown = 0
    for v in p[-180:]:
        peak = max(peak, v)
        drawdown = min(drawdown, v / peak - 1)
    proto = get(f"https://api.llama.fi/protocol/{slug}")
    tvl = series([(x["date"], x["totalLiquidityUSD"]) for x in proto["tvl"]], as_of)
    rev = series(get(f"https://api.llama.fi/summary/fees/{slug}?dataType=dailyRevenue")["totalDataChart"], as_of)
    rev_end, tvl_end = max(rev), max(tvl)
    last, prev = window(rev, rev_end, 30), window(rev, rev_end, 30, 30)
    tvl_old = tvl.get((date.fromisoformat(tvl_end) - timedelta(days=90)).isoformat())
    ends = {"P": px[-1][0], "R": px[-1][0], "F1": tvl_end, "F2": tvl_end, "F3": rev_end, "F4": rev_end, "F5": as_of}
    mcap = proto.get("mcap")
    rows = [
        ("P1", "price", "价格", p[-1], "USD", "Binance"),
        ("P2", "ret_30d", "30 日涨跌", pct(p[-1], p[-31]), "%", "Binance"),
        ("P3", "ret_90d", "90 日涨跌", pct(p[-1], p[-91]), "%", "Binance"),
        ("P4", "ret_365d", "365 日涨跌", pct(p[-1], p[-366]) if len(p) > 366 else None, "%", "Binance"),
        ("R1", "vol_30d", "30 日年化波动率", round(statistics.stdev(ret[-30:]) * math.sqrt(365) * 100, 1), "%", "Binance"),
        ("R2", "drawdown_180d", "180 日最大回撤", round(drawdown * 100, 1), "%", "Binance"),
        ("R3", "volume_30d", "30 日日均成交额", round(statistics.mean(r[2] for r in px[-30:])), "USD", "Binance"),
        ("R4", "corr_btc_90d", "90 日与 BTC 相关性", round(statistics.correlation(ret[-90:], bret[-90:]), 2), "", "Binance"),
        ("F1", "tvl", "锁仓量", round(tvl[tvl_end]), "USD", "DefiLlama"),
        ("F2", "tvl_90d_ago", "90 日前锁仓量", round(tvl_old) if tvl_old else None, "USD", "DefiLlama"),
        ("F3", "revenue_30d", "近 30 日协议收入", rounded(last), "USD", "DefiLlama"),
        ("F4", "revenue_prev_30d", "前一个 30 日协议收入", rounded(prev), "USD", "DefiLlama"),
        ("F5", "mcap", "流通市值", round(mcap) if mcap else None, "USD", "DefiLlama"),
    ]
    return [dict(id=i, metric=m, name=n, value=v, unit=u, source=s, as_of=ends.get(i) or ends[i[0]]) for i, m, n, v, u, s in rows]


if __name__ == "__main__":
    as_of = sys.argv[1]
    btc = closes("BTC", as_of)
    out = {}
    for symbol, slug in ASSETS.items():
        try:
            out[symbol] = evidence(symbol, slug, btc, as_of)
        except Exception as e:  # 单个资产取数失败不影响其他资产，但要说清楚
            print(f"跳过 {symbol}：{e!r}", file=sys.stderr)
    (DATA / "snapshot.json").write_text(json.dumps({"as_of": as_of, "assets": out}, ensure_ascii=False, indent=1) + "\n")
    print("已保存", ", ".join(out))
