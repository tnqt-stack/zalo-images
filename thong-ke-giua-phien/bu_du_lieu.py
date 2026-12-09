"""Bù data.json dự phòng (VNDirect) thành data.json đủ cho mẫu chuẩn build.py khi VCBS hết lượt.

Chạy từ gốc kho zalo-images, SAU khi du_phong.py ISO --phien giua|cuoi đã ghi data.json vào thư mục ngày thật:
  python3.13 thong-ke-giua-phien/bu_du_lieu.py ISO --phien giua --mcp /tmp/mcp.json
File --mcp (UTF-8 JSON) do routine ghi từ BrokerDesk + Masvn:
  {"contrib": {"up": [[mã, điểm]...], "down": [[mã, điểm âm]...]},          # Masvn get_index_contribution
   "foreign": {"net": đồng, "buy": [[mã, tỷ]...], "sell": [[mã, tỷ âm]...]}, # BrokerDesk anh_chup_thi_truong
   "industries": [[tên viết thường, %], [..]], "lagging": [[tên, %], [..]],
   "breadth": {"up": n, "down": n, "flat": n}}                                # chỉ dùng cho cuối phiên
Thanh khoản cùng giờ (hôm qua, TB 1 tuần, 2 tuần, 1 tháng) tính từ data.json các ngày đã lưu trong kho,
cùng quy ước VCBS: TB các phiên có ngày trong 7/14/30 ngày lịch trước hôm nay. Mẫu chỉ dùng mốc cuối của
mỗi chuỗi, các mốc trước được đệm cho qua bước kiểm tra. Mã thoát 0 = đã ghi, 4 = thiếu số, không dựng.
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
TZ = dt.timezone(dt.timedelta(hours=7))
UA = {"User-Agent": "Mozilla/5.0"}


def fail(msg):
    print(json.dumps({"loi": msg}, ensure_ascii=False))
    sys.exit(4)


def http_json(url, data=None, headers=None):
    import time
    h = dict(UA, Accept="*/*", **(headers or {}))
    for i in range(6):  # Vietcap hay trả 502 ngắt quãng
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=25).read()
            break
        except Exception:
            if i == 5:
                raise
            time.sleep(5)
    if raw[:2] == b"\x1f\x8b":
        import gzip
        raw = gzip.decompress(raw)
    return json.loads(raw)


def history(folder, day, phien):
    """{ngày: (khớp lệnh mốc cuối, tổng gồm thỏa thuận hoặc None, KL sáng)} của các ngày trước `day`."""
    out = {}
    for f in folder.glob("20??-??-??/data.json"):
        d = f.parent.name
        if d >= day:
            continue
        try:
            j = json.loads(f.read_text("utf8"))
            c = j["liq"]["curr"][-1]
            if not c or c <= 0:
                continue
            tot = (j["liq"].get("total") or {}).get("curr") if phien == "cuoi" else None
            out[d] = (c, tot, j.get("morning_volume"))
        except Exception:
            continue
    return out


def avg(h, day, days, idx):
    lo = (dt.date.fromisoformat(day) - dt.timedelta(days=days)).isoformat()
    xs = [h[k][idx] for k in sorted(h) if lo < k < day and h[k][idx]]
    if not xs:
        fail(f"không có phiên nào trong {days} ngày trước {day} để tính TB")
    return sum(xs) / len(xs)


def vn30f_ref(day):
    """Giá đóng cửa phiên trước của VN30F1M (DNSE), làm tham chiếu."""
    d0 = dt.datetime.fromisoformat(day + "T00:00:00+07:00")
    url = ("https://services.entrade.com.vn/chart-api/v2/ohlcs/derivative?symbol=VN30F1M&resolution=1D"
           f"&from={int((d0 - dt.timedelta(days=12)).timestamp())}&to={int(d0.timestamp())}")
    j = http_json(url)
    rows = [(dt.datetime.fromtimestamp(t, TZ).date().isoformat(), c) for t, c in zip(j["t"], j["c"])]
    rows = [r for r in rows if r[0] < day]
    return rows[-1][1] if rows else None


def vci_atc(day):
    """Giá trị ATC (14:30–14:45) từ lũy kế từng phút của Vietcap, tỷ đồng."""
    to = int(dt.datetime.fromisoformat(day + "T15:01:00+07:00").timestamp())
    body = json.dumps({"timeFrame": "ONE_MINUTE", "symbols": ["VNINDEX"], "to": to, "countBack": 120}).encode()
    j = http_json("https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart", body,
                  {"Content-Type": "application/json", "Referer": "https://trading.vietcap.com.vn/"})[0]
    pts = {}
    for t, v in zip(j["t"], j["accumulatedValue"]):
        x = dt.datetime.fromtimestamp(int(t), TZ)
        if x.date().isoformat() == day:
            pts[x.strftime("%H:%M")] = v / 1e3
    before = [v for k, v in pts.items() if k < "14:30"]
    after = [v for k, v in pts.items() if k >= "14:45"]
    if not before or not after:
        return None
    return max(after) - max(before)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("day")
    p.add_argument("--phien", choices=["giua", "cuoi"], required=True)
    p.add_argument("--mcp", required=True)
    a = p.parse_args()
    day, phien = a.day, a.phien
    folder = ROOT / ("thong-ke-giua-phien" if phien == "giua" else "thong-ke-cuoi-phien")
    path = folder / day / "data.json"
    if not path.exists():
        fail(f"chưa có {path}")
    d = json.loads(path.read_text("utf8"))
    m = json.loads(pathlib.Path(a.mcp).read_text("utf8"))
    n = 31 if phien == "giua" else 55
    cur = d["liq"]["curr"][-1] if phien == "cuoi" else d["liq"]["curr"][30]
    if not cur or cur <= 0:
        fail("data.json dự phòng chưa có giá trị khớp lệnh")
    h = history(folder, day, phien)
    if not h:
        fail("kho không có lịch sử thanh khoản")
    prev = h[max(h)][0]
    w1, w2, mo = (avg(h, day, k, 0) for k in (7, 14, 30))
    pad = lambda v: [0] * (n - 1) + [round(v, 1)]
    liq = {"curr": pad(cur), "prev": pad(prev), "week1": pad(w1), "week2": pad(w2), "month": pad(mo),
           "put_through": round(d["liq"]["put_through"], 1)}
    if phien == "cuoi":
        atc = None
        try:
            atc = vci_atc(day)
        except Exception as e:
            print("Vietcap ATC lỗi:", e)
        if not atc or not 0 < atc < cur:
            fail("không tính được giá trị ATC từ Vietcap")
        c51 = round(cur - atc, 1)
        liq["curr"] = [0] * 51 + [c51] * 3 + [round(cur, 1)]
        tot = d["liq"].get("total") or {}
        tcur = tot.get("curr")
        if not tcur:
            fail("thiếu tổng giá trị giao dịch hôm nay")
        tprev = tot.get("prev") or h[max(h)][1]
        liq["total"] = {"curr": round(tcur, 1), "prev": round(tprev, 1),
                        "week1": round(avg(h, day, 7, 1), 1), "week2": round(avg(h, day, 14, 1), 1),
                        "month": round(avg(h, day, 30, 1), 1)}
    d["liq"] = liq
    for k in ("contrib", "foreign", "industries", "lagging", "breadth"):
        if m.get(k):
            d[k] = m[k]
    br = d.get("breadth")
    if br is not None and not all(isinstance(br.get(k), int) for k in ("up", "down", "flat")):
        d.pop("breadth")
    for s, v in (m.get("pct") or {}).items():  # % giá từ BrokerDesk cho mã VNDirect còn thiếu
        if not isinstance(d["pct"].get(s), (int, float)) and isinstance(v, (int, float)):
            d["pct"][s] = v
    uni = json.loads((folder / "universe.json").read_text("utf8"))["groups"]
    miss = [s for g in uni.values() for s in g if not isinstance(d["pct"].get(s), (int, float))]
    if miss:
        fail(f"thiếu % giá {len(miss)} mã: {miss[:10]}")
    ct = d.get("contrib") or {}
    if len(ct.get("up", [])) < 4 or len(ct.get("down", [])) < 4:
        fail("thiếu kéo/đè chỉ số (cần ít nhất 4 mã mỗi bên)")
    if not isinstance((d.get("foreign") or {}).get("net"), (int, float)):
        fail("thiếu khối ngoại")
    if len(d.get("industries") or []) < 2:
        fail("thiếu ngành (cần 2 ngành)")
    if not d["deriv"].get("ref"):
        try:
            d["deriv"]["ref"] = vn30f_ref(day)
        except Exception as e:
            print("DNSE VN30F lỗi:", e)
        if not d["deriv"].get("ref"):
            fail("thiếu tham chiếu VN30F")
    if phien == "giua":
        # Lịch sử KL sáng: thêm các ngày dự phòng trước đó (build.py chỉ tự ghi ngày đang dựng)
        hf = folder / "history.json"
        hj = json.loads(hf.read_text("utf8"))
        mv = hj["morning_volume"]
        for k, (_, _, vol) in h.items():
            if k not in mv and vol:
                mv[k] = vol
        hj["morning_volume"] = {k: mv[k] for k in sorted(mv)[-40:]}
        hf.write_text(json.dumps(hj, ensure_ascii=False, indent=0), "utf8")
    d["source"] = "VNDirect, Vietcap, BrokerDesk, Masvn" if phien == "cuoi" else "VNDirect, BrokerDesk, Masvn"
    d["contrib_source"] = "Masvn"
    d.pop("phien", None)
    d.pop("provisional", None)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf8")
    print(f"OK {path} · khớp {cur:.0f} · hôm qua {prev:.0f} · TB1T {mo:.0f}")


if __name__ == "__main__":
    main()
