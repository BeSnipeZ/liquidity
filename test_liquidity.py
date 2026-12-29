"""Self-test of the computing logic, no chart and no network needed.

    C:\\MCP-Server\\tradingview\\.venv\\Scripts\\python.exe test_liquidity.py
"""
from datetime import date, datetime, time

import liquidity as L


def c(ny_day, clock, high, low, close=None, duration=900):
    t = int(datetime.combine(ny_day, clock, L.NY).timestamp())
    return (t, duration, high, low, high if close is None else close)


def test_trading_day():
    assert L.trading_day(c(date(2026, 9, 23), time(18, 0), 1, 1)[0]) == date(2026, 9, 24)
    assert L.trading_day(c(date(2026, 9, 23), time(17, 45), 1, 1)[0]) == date(2026, 9, 23)


def test_session_and_sweep():
    day = date(2026, 9, 24)
    candles = [
        c(day, time(2, 0), 110, 100),   # London
        c(day, time(4, 45), 105, 95),   # London low 95
        c(day, time(5, 30), 104, 96),   # after London, nothing swept yet
        c(day, time(6, 0), 100, 94),    # sweeps 95
    ]
    now = candles[-1][0] + 900
    lv = {z["name"]: z for z in L.session_levels(candles, now)}
    assert lv["London low"]["price"] == 95 and lv["London high"]["price"] == 110
    assert L.level_status(candles, 95, "low", lv["London low"]["since"]) == candles[3][0]
    assert L.level_status(candles, 110, "high", lv["London high"]["since"]) is None


def test_fvg():
    day = date(2026, 9, 24)
    candles = [c(day, time(10, 0), 100, 90), c(day, time(10, 15), 120, 99), c(day, time(10, 30), 125, 110)]
    assert L.fvg_origin(candles, 100, 110) == ("bull", candles[2][0] + 900)
    bear = [c(day, time(10, 0), 130, 120), c(day, time(10, 15), 121, 100), c(day, time(10, 30), 110, 100)]
    assert L.fvg_origin(bear, 110, 120)[0] == "bear"

    since = candles[2][0] + 900
    wick = [c(day, time(10, 45), 115, 99, 112, 60)]           # wick below the zone, close above
    assert L.fvg_status(wick, candles, "bull", 100, 110, since, since + 3600)[0] == "filled"
    frame = candles + [c(day, time(10, 45), 112, 95, 97)]     # 15m close below the zone
    assert L.fvg_status(wick, frame, "bull", 100, 110, since, since + 3600)[0] == "inverted"
    assert L.fvg_status([], [], "bull", 100, 110, since, since)[0] == "untouched"


def test_resample_4h_grid():
    day = date(2026, 9, 24)
    four = L.resample([c(day, time(6, 0), 1, 1), c(day, time(9, 45), 2, 0)], "4h")
    assert len(four) == 1 and four[0][0] == int(datetime.combine(day, time(6, 0), L.NY).timestamp())


def test_ultimate_study():
    day = date(2026, 9, 24)
    bars = [c(day, time(10, 0), 100, 90), c(day, time(10, 15), 120, 99), c(day, time(10, 30), 125, 110)]
    chart = {"symbol": "CME_MINI:MNQ1!", "resolution": "15", "bars": [(b[0], b[2], b[3], b[4]) for b in bars],
             "studies": {"Ultimate ICT [SDF]": [
                 {"k": "lines", "y1": 130.0, "y2": 130.0, "t": "", "ex": "r", "st": "sol"},   # EQH
                 {"k": "lines", "y1": 80.0, "y2": 80.0, "t": "", "ex": "r", "st": "sol"},     # EQL
                 {"k": "lines", "y1": 140.0, "y2": 140.0, "t": "", "ex": "n", "st": "dsh"},   # other line
                 {"k": "boxes", "y1": 110.0, "y2": 100.0, "t": "FVG", "ex": "", "st": ""},
                 {"k": "boxes", "y1": 112.0, "y2": 95.0, "t": "1h FVG", "ex": "", "st": ""},
                 {"k": "boxes", "y1": 125.0, "y2": 90.0, "t": "NYAM", "ex": "", "st": ""},
                 {"k": "lines", "y1": 150.0, "y2": 150.0, "t": "", "ex": "r", "st": "dsh"},   # 30m EQH
                 {"k": "labels", "y1": 150.0, "y2": 150.0, "t": "30m EQH", "ex": "", "st": ""},
                 {"k": "lines", "y1": 160.0, "y2": 160.0, "t": "", "ex": "r", "st": "dsh"},   # dashed, no label
                 {"k": "labels", "y1": 85.0, "y2": 85.0, "t": "▲ LONG\nEQL", "ex": "", "st": ""},
                 {"k": "boxes", "y1": 105.0, "y2": 95.0, "t": "1h OB+", "ex": "", "st": ""},
                 {"k": "boxes", "y1": 135.0, "y2": 128.0, "t": "1h OB-", "ex": "", "st": ""},
                 {"k": "boxes", "y1": 110.0, "y2": 100.0, "t": "iFVG", "ex": "", "st": ""}]}}
    names = [(z["name"], z["price"]) for z in L.evaluate(chart, [])["levels"] if z["source"] == "study"]
    assert ("EQH", 130.0) in names and ("EQL", 80.0) in names and all(p != 140.0 for _, p in names)
    assert ("EQH 30m", 150.0) in names and all(p not in (160.0, 85.0) for _, p in names)
    obs = {z["direction"]: z for z in L.evaluate(chart, [])["levels"] if z["kind"] == "ob"}
    assert obs["bull"]["name"] == "OB 1h" and obs["bull"]["bottom"] == 95.0 and obs["bear"]["price"] == 135.0
    assert "OB 1h bull" in L.text(L.evaluate(chart, []))
    assert ("FVG Chart", 110.0) in names and ("FVG 1h", 112.0) in names
    assert all(p != 125.0 for _, p in names)
    fvg = next(z for z in L.evaluate(chart, [])["levels"] if z["name"] == "FVG Chart")
    assert fvg["direction"] == "bull"
    ifvg = next(z for z in L.evaluate(chart, [])["levels"] if z["kind"] == "ifvg")
    assert ifvg["name"] == "iFVG Chart" and ifvg["direction"] == "bear" and ifvg["status"] == "open"
    assert "iFVG Chart bear" in L.text(L.evaluate(chart, []))


def test_text_output():
    r = {"symbol": "CME_MINI:NQ1!", "price": 100.0, "now": 0, "levels": [
        {"name": "PDH", "price": 110.0, "kind": "high", "status": "open", "time": None},
        {"name": "FVG 1h", "price": 99.0, "bottom": 98.0, "kind": "fvg", "status": "tapped", "time": None,
         "direction": "bull", "price_inside": False},
        {"name": "FVG 4h", "price": 90.0, "bottom": 89.0, "kind": "fvg", "status": "filled", "time": None,
         "direction": None, "price_inside": False}]}
    out = L.text(r)
    assert "PDH" in out and "FVG 1h bull" in out and "FVG 4h" not in out and "--all" in out
    assert "FVG 4h" in L.text(r, show_all=True)


def test_yahoo_symbol():
    assert L.yahoo_symbol("CME_MINI:NQ1!") == "NQ=F" and L.yahoo_symbol("CME_MINI:MNQH2027") == "MNQ=F"
    assert L.yahoo_symbol("COMEX:GC1!") == "GC=F" and L.yahoo_symbol("NASDAQ:NVDA") is None


def test_other_contract_is_refused():
    c15 = [(0, 900, 101.0, 99.0, 100.0)]
    L.check_same_contract(c15, [(840, 101.0, 99.0, 100.1)], "1")
    try:
        L.check_same_contract(c15, [(840, 102.0, 100.0, 101.0)], "1")
    except RuntimeError:
        return
    raise AssertionError("another contract was accepted")


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
    print("ok")
