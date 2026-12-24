"""Lấy thống kê HOSE từ hai API công khai của VNDirect (Python 3.12+)."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
VN = dt.timezone(dt.timedelta(hours=7))
CHART = "https://dchart-api.vndirect.com.vn/dchart/history"
FINFO = "https://api-finfo.vndirect.com.vn/v4/"
PERIODS = ("curr", "prev", "week1", "week2", "month")


def get(url, **params):
    # dchart phục vụ định dạng UDF và có thể từ chối Accept: application/json.
    headers = {"User-Agent": "Mozilla/5.0"}
    if url.startswith(FINFO):
        headers["Accept"] = "application/json"
    with urlopen(Request(url + "?" + urlencode(params), headers=headers), timeout=20) as r:
        payload = json.load(r)
    if not isinstance(payload, dict):
        raise ValueError("phản hồi JSON không phải object")
    return payload


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def positive(value):
    return number(value) and value > 0


def minute(n):
    return f"{n // 60:02d}:{n % 60:02d}"


def candles(symbol, day, cutoff):
    start = dt.datetime.combine(day, dt.time(9), VN)
    end = dt.datetime.combine(day, dt.time.fromisoformat(cutoff), VN)
    result = get(CHART, symbol=symbol, resolution=1,
                 **{"from": int(start.timestamp()), "to": int(end.timestamp()) + 59})
    if result.get("s") != "ok":
        raise ValueError(f"{symbol} ngày {day}: dchart trả {result.get('s')!r}")
    out = {}
    for t, high, low, close in zip(*(result[k] for k in ("t", "h", "l", "c")), strict=True):
        stamp = dt.datetime.fromtimestamp(t, VN)
        tm = stamp.strftime("%H:%M")
        if stamp.date() != day or tm > cutoff or not ("09:15" <= tm <= "11:30" or "13:00" <= tm <= "14:45"):
            continue
        if not all(positive(v) for v in (low, high, close)) or not low <= close <= high:
            raise ValueError(f"{symbol} {tm}: nến OHLC không hợp lệ")
        if tm in out and out[tm] != (high, low, close):
            raise ValueError(f"{symbol} {tm}: hai nến khác nhau")
        out[tm] = (high, low, close)
    return dict(sorted(out.items()))


def rows(endpoint, query, size):
    result = get(FINFO + endpoint, q=query, size=size, sort="date:desc")
    data = result.get("data")
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise ValueError(f"{endpoint}: thiếu danh sách data")
    return data


def chart_reference(day):
    """Xác nhận hai phiên liên tiếp khi Finfo chưa có bản ghi chỉ số hôm nay."""
    start = dt.datetime.combine(day - dt.timedelta(days=20), dt.time(), VN)
    end = dt.datetime.combine(day, dt.time(23, 59), VN)
    daily = get(CHART, symbol="VNINDEX", resolution="D",
                **{"from": int(start.timestamp()), "to": int(end.timestamp())})
    if daily.get("s") != "ok":
        raise ValueError("thiếu nến ngày để xác nhận phiên tham chiếu")
    closes = {dt.datetime.fromtimestamp(t, VN).date(): c
              for t, c in zip(daily["t"], daily["c"], strict=True)}
    previous = max((d for d in closes if d < day), default=None)
    if day not in closes or previous is None or not positive(closes[previous]):
        raise ValueError("chưa xác nhận được ngày giao dịch liền trước")
    return {"date": previous.isoformat(), "close": closes[previous]}


def session_row(row, closing):
    try:
        tm = dt.time.fromisoformat(row["time"])
    except (KeyError, TypeError, ValueError):
        return False
    return tm >= dt.time(15) if closing else dt.time(11, 30) <= tm < dt.time(13)


def index_values(bars, today, previous, closing):
    end = "14:45" if closing else "11:30"
    # Nến 11:29 bao phủ phút giao dịch cuối nếu nguồn không có nhãn 11:30.
    last = max(bars, default="")
    if last not in ({end} if closing else {"11:29", end}):
        raise ValueError(f"VNINDEX cần nến cuối {end}, nhận {last or 'chuỗi rỗng'}")
    in_session = session_row(today, closing)
    # Nến 1 phút cuối có thể lệch vài phần trăm điểm so với giá chốt (lệnh cuối/ATC);
    # chỉ dừng khi lệch quá 1%, còn lại dùng close của snapshot cho mốc cuối như VCBS.
    if in_session and positive(today.get("close")) and \
            abs(today["close"] - bars[last][2]) > 0.01 * today["close"]:
        raise ValueError(f"close của snapshot lệch quá 1% so với nến cuối {last}")
    matched = in_session
    if closing and not matched:
        raise ValueError("thiếu bản ghi VNINDEX sau 15:00 có close khớp nến 14:45")
    ref = previous.get("close")
    if positive(today.get("close")) and number(today.get("change")):
        calculated = round(today["close"] - today["change"], 8)
        if positive(ref) and abs(ref - calculated) > 0.005:
            raise ValueError("tham chiếu VNINDEX bất nhất giữa bản ghi ngày và phiên trước")
        ref = calculated
    if not positive(ref):
        raise ValueError("thiếu tham chiếu VNINDEX")
    series = [[tm, v[2]] for tm, v in bars.items() if int(tm[-2:]) % 5 == 0 and tm < end]
    series.append([end, today["close"] if in_session and positive(today.get("close")) else bars[last][2]])
    required = 39 if closing else 20
    if len(series) < required or series[0][0] != "09:15" or (closing and "13:00" not in bars):
        raise ValueError(f"chuỗi VNINDEX thiếu đầu phiên hoặc thiếu mẫu 5 phút ({len(series)} mốc)")
    # Nếu có lỗ hổng nến thì chỉ bản ghi toàn phiên mới xác nhận được cực trị.
    needed = list(range(555, 690)) + (list(range(780, 870)) if closing else [])
    complete = all(minute(n) in bars for n in needed)
    high = today.get("high") if matched else None
    low = today.get("low") if matched else None
    if complete:
        high = high if positive(high) else max(v[0] for v in bars.values())
        low = low if positive(low) else min(v[1] for v in bars.values())
    low_time = min(bars, key=lambda tm: bars[tm][2]) if complete else None
    ix = dict(value=series[-1][1], ref=ref, high=high, low=low, low_time=low_time)
    if ((high is not None and (not positive(high) or high < max(v for _, v in series)))
            or (low is not None and (not positive(low) or low > min(v for _, v in series)))):
        raise ValueError("biên độ VNINDEX không bao trọn chuỗi chỉ số")
    return ix, series, today if matched else {}


def trade_price(symbol, day, cutoff):
    # Dùng giá khớp (nghìn đồng) cùng đơn vị basicPrice. Đọc hết các trang
    # đến giờ cắt, kể cả khi chạy lại sau khi phiên chiều đã bắt đầu.
    best = None
    for page in range(1, 101):
        chunk = get(FINFO + "stock_intraday_latest", q=f"code:{symbol}", size=5000,
                    page=page, sort="time")["data"]
        if not isinstance(chunk, list):
            raise ValueError("stock_intraday_latest thiếu danh sách data")
        for r in chunk:
            if r.get("code") != symbol or r.get("tradingDate") != day:
                continue
            tm = dt.time.fromisoformat(r["time"])
            if tm <= cutoff and positive(r["last"]) and positive(r["accumulatedVol"]):
                key = (tm, r["accumulatedVol"], r["last"])
                best = max(best, key) if best else key
        if len(chunk) < 5000 or (chunk and chunk[-1].get("tradingDate") == day
                                 and dt.time.fromisoformat(chunk[-1]["time"]) > cutoff):
            return best[-1] if best else None
    raise ValueError(f"{symbol}: chưa đọc hết trang lệnh khớp")


def pct_values(symbols, day, closing, warnings):
    pct = dict.fromkeys(symbols)
    stocks = rows("stock_prices", f"code:{','.join(symbols)}~date:{day}", len(symbols))
    for r in stocks:
        s = r.get("code")
        # Nhận cả HNX: mã chuyển sang HOSE 28/12/2026 có thể còn ghi sàn cũ, còn danh sách mã đã chọn sẵn
        if (s not in pct or r.get("date") != day or r.get("floor") not in ("HOSE", "HNX")
                or not positive(r.get("basicPrice"))):
            continue
        if session_row(r, closing):
            price = r.get("close") if positive(r.get("nmVolume")) else None
        elif not closing:
            try:
                price = trade_price(s, day, dt.time(11, 30, 59))
            except HTTPError:
                raise
            except (OSError, ValueError, KeyError, TypeError) as exc:
                warnings.append(f"pct.{s}: {exc}")
                continue
        else:
            continue
        if positive(price):
            pct[s] = (price - r["basicPrice"]) / r["basicPrice"] * 100
    return pct


def scaled(row, key, divisor=1):
    v = row.get(key)
    if number(v) and v >= 0:
        return v / divisor if divisor != 1 else v
    return None


def last_candle(symbol, day, closing):
    end = "14:45" if closing else "11:30"
    bars = candles(symbol, day, end)
    last = max(bars, default="")
    if last in ({end} if closing else {"11:29", end}):
        return bars[last][2]
    return None


def collect(day, phien, trial, now):
    from build import vn30f_code
    iso = day.isoformat()
    if day > now.date() or day.weekday() >= 5:
        raise ValueError("ngày tương lai hoặc cuối tuần")
    before_close = day == now.date() and now.time() < dt.time(15)
    closing = phien == "cuoi" and not before_close
    if phien == "cuoi" and before_close and not trial:
        raise ValueError("chưa đến 15:00 giờ Việt Nam")
    if day == now.date() and now.time() < dt.time(11, 30):
        raise ValueError("chưa hết phiên sáng")
    cutoff = "14:45" if closing else "11:30"
    bars = candles("VNINDEX", day, cutoff)
    warnings = []
    try:
        history = rows("vnmarket_prices", f"code:VNINDEX~date:lte:{iso}", 2)
    except HTTPError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if closing:
            raise
        history = []
        warnings.append(f"vnmarket_prices: {exc}")
    history = sorted((r for r in history if r.get("code") == "VNINDEX" and r.get("floor") == "HOSE"
                      and r["date"] <= iso), key=lambda r: r["date"], reverse=True)
    today = next((r for r in history if r["date"] == iso), {})
    previous = next((r for r in history if r["date"] < iso), {})
    last_weekday = day - dt.timedelta(days=3 if day.weekday() == 0 else 1)
    if not today and (previous.get("date") != last_weekday.isoformat() or not session_row(previous, True)):
        previous = chart_reference(day)
    ix, series, snapshot = index_values(bars, today, previous, closing)
    directory = ROOT if phien == "giua" else ROOT.parent / "thong-ke-cuoi-phien"
    groups = json.loads((directory / "universe.json").read_text("utf8"))["groups"]
    symbols = [s for g in groups.values() for s in g]
    pct = dict.fromkeys(symbols)
    contract, name = vn30f_code(day)
    deriv = dict(name=name, price=None, ref=None, vn30=None)
    try:
        deriv["vn30"] = last_candle("VN30", day, closing)
        deriv["price"] = last_candle(contract, day, closing)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        warnings.append(f"deriv: {exc}")
    try:
        pct = pct_values(symbols, iso, closing, warnings)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        warnings.append(f"pct: {exc}")

    end_of_day = phien == "cuoi"
    count = 55 if end_of_day else 31
    liq = {k: [None] * count for k in PERIODS}
    # Bản thử trước 15h chỉ ghi vào mốc sáng trong dãy 55 phần tử.
    slot = 54 if closing else 30
    liq["curr"][slot] = scaled(snapshot, "nmValue", 1e9)
    liq["put_through"] = scaled(snapshot, "ptValue", 1e9)
    data = dict(date=iso, time="15:00" if closing else "11:30",
                asof=snapshot["time"][:5] if snapshot else max(bars),
                source="VNDirect", phien=phien, provisional=not closing,
                index=ix, series=series, liq=liq, pct=pct,
                contrib={"up": [], "down": []}, industries=[],
                foreign={"net": None, "buy": [], "sell": []},
                deriv=deriv)
    if end_of_day:
        liq["total"] = dict.fromkeys(PERIODS)
        if closing:
            liq["total"]["curr"] = scaled(snapshot, "accumulatedVal", 1e9)
            if session_row(previous, True):
                liq["total"]["prev"] = scaled(previous, "accumulatedVal", 1e9)
                liq["prev"][-1] = scaled(previous, "nmValue", 1e9)
        data["lagging"] = []
        # Thành phần VNINDEX khác tập chứng khoán dùng để đếm độ rộng của VCBS.
        data["breadth"] = dict.fromkeys(("up", "down", "flat"))
    else:
        data["morning_volume"] = scaled(snapshot, "accumulatedVol")
    return data, warnings


def coverage(data):
    found, missing = [], []
    def visit(name, value):
        if isinstance(value, dict):
            for k, v in value.items():
                visit(f"{name}.{k}" if name else k, v)
        elif isinstance(value, list):
            n = sum(v is not None for v in value)
            if n:
                found.append(f"{name} ({n}/{len(value)})")
            if not n or n != len(value):
                missing.append(f"{name} ({len(value)-n} mốc trống)" if value else name)
        else:
            (found if value is not None else missing).append(name)
    visit("", data)
    return found, missing


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("date", type=dt.date.fromisoformat, metavar="ISO")
    p.add_argument("--phien", choices=("giua", "cuoi"), default="giua")
    p.add_argument("--thu", action="store_true", help="ghi vào _du-phong-thu/ISO")
    a = p.parse_args()
    base = ROOT if a.phien == "giua" else ROOT.parent / "thong-ke-cuoi-phien"
    directory = (base / "_du-phong-thu" if a.thu else base) / a.date.isoformat()
    try:
        data, warnings = collect(a.date, a.phien, a.thu, dt.datetime.now(VN))
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / "data.json"
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            staged = Path(tmp) / "data.json"
            staged.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", "utf8")
            if a.thu:
                staged.replace(target)
            else:
                # Tạo nguyên file, giữ cả bản VCBS vừa xuất hiện trong khi tải.
                try:
                    os.link(staged, target)
                except FileExistsError:
                    if json.loads(target.read_text("utf8")) != data:
                        raise ValueError(f"{target} đã có dữ liệu khác, giữ bản hiện có") from None
        found, missing = coverage(data)
        print("VNDirect |", target, "\nĐủ:", ", ".join(found), "\nThiếu:", ", ".join(missing))
        for message in warnings:
            print(message)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        print(f"DỪNG 4 | VNDirect | {a.date}: {exc}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
