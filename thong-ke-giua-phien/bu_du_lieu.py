"""Bù data.json dự phòng (VNDirect) thành data.json đủ cho mẫu chuẩn build.py khi VCBS hết lượt.

Chạy từ gốc kho zalo-images, SAU khi du_phong.py ISO --phien giua|cuoi đã ghi data.json vào thư mục ngày thật:
  python3.13 thong-ke-giua-phien/bu_du_lieu.py ISO --phien giua|cuoi
Toàn bộ bằng API, không gọi MCP:
- Bảng giá Vietcap toàn bộ cổ phiếu HOSE: kéo/đè (giá tham chiếu, giá khớp, số CP niêm yết; chuẩn hóa để tổng
  đóng góp bằng đúng mức thay đổi VN-Index), % giá 60 mã, khối ngoại (mua trừ bán từng mã), độ rộng HOSE,
  ngành = điểm đóng góp gộp theo ICB cấp 2 (phân ngành Vietcap IQ), cùng cách VCBS.
- ATC (cuối phiên): lũy kế từng phút Vietcap. VN30F: DNSE.
--mcp (tùy chọn): JSON cùng khóa (foreign, industries, lagging, breadth, pct) chỉ để bù phần API thiếu.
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
CHUYEN_SAN = "2026-12-28"  # 299 mã HNX giao dịch trên HOSE từ ngày này: HOSE từ khoảng 404 lên khoảng 703 mã
THIEU_TOI_DA = 30  # quá số mã thiếu giá tham chiếu hoặc số CP niêm yết này thì kéo/đè không còn đáng tin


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


def vn30f(day):
    """(giá phiên `day`, giá đóng cửa phiên trước làm tham chiếu) của VN30F1M từ DNSE."""
    d0 = dt.datetime.fromisoformat(day + "T00:00:00+07:00")
    url = ("https://services.entrade.com.vn/chart-api/v2/ohlcs/derivative?symbol=VN30F1M&resolution=1D"
           f"&from={int((d0 - dt.timedelta(days=12)).timestamp())}&to={int(d0.timestamp()) + 86400}")
    j = http_json(url)
    rows = [(dt.datetime.fromtimestamp(t, TZ).date().isoformat(), c) for t, c in zip(j["t"], j["c"])]
    now = [c for d, c in rows if d == day]
    old = [c for d, c in rows if d < day]
    return (now[-1] if now else None), (old[-1] if old else None)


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


def ten_nganh(x):
    x = str(x).lower()
    return "chứng khoán" if x == "dịch vụ tài chính" else x


def vci_market(ref, value, day, n=5):
    """Từ bảng giá Vietcap toàn bộ mã HOSE: kéo/đè, % giá, khối ngoại, độ rộng, ngành (điểm đóng góp
    gộp theo ICB cấp 2, cùng cách VCBS). Trả dict, thiếu phần nào thì bỏ phần đó."""
    hdr = {"Referer": "https://trading.vietcap.com.vn/", "Accept-Encoding": "gzip"}
    syms = [x["symbol"] for x in http_json(
        "https://trading.vietcap.com.vn/api/price/symbols/getByGroup?group=HOSE", headers=hdr)]
    rows, fx, br, thieu = [], [], {"up": 0, "down": 0, "flat": 0}, 0
    for i in range(0, len(syms), 100):
        body = json.dumps({"symbols": syms[i:i + 100]}).encode()
        for o in http_json("https://trading.vietcap.com.vn/api/price/symbols/getList", body,
                           dict(hdr, **{"Content-Type": "application/json"})):
            L, m = o.get("listingInfo") or {}, o.get("matchPrice") or {}
            if (L.get("tradingDate") or day)[:10] != day:  # còn mang số phiên cũ, vd mã HNX nghỉ 24, 25/12/2026
                continue
            fx.append((L.get("symbol"), L.get("stockType"),
                       (m.get("foreignBuyValue") or 0) - (m.get("foreignSellValue") or 0)))
            if L.get("stockType") != "STOCK":
                continue
            p, r = m.get("matchPrice"), L.get("refPrice")
            if r and p and m.get("accumulatedVolume"):  # không đòi số CP để độ rộng cùng tập mã với khối ngoại
                br["up" if p > r else "down" if p < r else "flat"] += 1
            if not r or not L.get("listedShare"):
                thieu += 1
                continue
            rows.append((L["symbol"], r, p or r, L["listedShare"]))
    if len(rows) < (600 if day >= CHUYEN_SAN else 300):  # nguồn chưa nhận đủ mã chuyển sàn hoặc trả thiếu
        print(f"Vietcap: chỉ có {len(rows)} cổ phiếu HOSE đủ số phiên {day}, không dùng bảng giá")
        return {}
    out = {"pct": {s: round((p - r) / r * 100, 2) for s, r, p, _ in rows}, "breadth": br}
    cap = sum(r * sh for _, r, _, sh in rows)
    raw = [(s, ref * (p - r) * sh / cap) for s, r, p, sh in rows]
    tot = sum(v for _, v in raw)
    k = (value - ref) / tot if abs(tot) > 0.05 and 0.8 < (value - ref) / tot < 1.25 else 1
    raw = sorted(((s, v * k) for s, v in raw), key=lambda x: x[1])
    out["contrib"] = {"up": [[s, round(v, 2)] for s, v in raw[::-1][:n] if v > 0],
                      "down": [[s, round(v, 2)] for s, v in raw[:n] if v < 0]}
    st = sorted((x for x in fx if x[1] == "STOCK"), key=lambda x: x[2])
    out["foreign"] = {"net": round(sum(x[2] for x in fx)),
                      "buy": [[s, round(v / 1e9, 1)] for s, _, v in st[::-1][:4] if v > 0],
                      "sell": [[s, round(v / 1e9, 1)] for s, _, v in st[:5] if v < 0]}
    if thieu > THIEU_TOI_DA:
        print(f"Vietcap: {thieu} mã thiếu giá tham chiếu hoặc số CP niêm yết, bỏ kéo/đè và ngành")
        del out["contrib"]
        return out
    try:
        icb = {c["code"]: (c.get("icbLv2") or {}).get("name") for c in http_json(
            "https://iq.vietcap.com.vn/api/iq-insight-service/v2/company/search-bar?language=1",
            headers=hdr)["data"]}
        agg = {}
        for s, v in raw:
            if icb.get(s):
                agg[icb[s]] = agg.get(icb[s], 0) + v
        ind = sorted(agg.items(), key=lambda x: x[1])
        out["industries"] = [[ten_nganh(t), round(v, 3)] for t, v in ind[::-1][:2] if v > 0]
        out["lagging"] = [[ten_nganh(t), round(v, 3)] for t, v in ind[:2] if v < 0]
    except Exception as e:
        print("Vietcap ngành lỗi:", e)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("day")
    p.add_argument("--phien", choices=["giua", "cuoi"], required=True)
    p.add_argument("--mcp", help="(tùy chọn) JSON bù phần API thiếu")
    a = p.parse_args()
    day, phien = a.day, a.phien
    folder = ROOT / ("thong-ke-giua-phien" if phien == "giua" else "thong-ke-cuoi-phien")
    path = folder / day / "data.json"
    if not path.exists():
        fail(f"chưa có {path}")
    d = json.loads(path.read_text("utf8"))
    m = json.loads(pathlib.Path(a.mcp).read_text("utf8")) if a.mcp else {}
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
    v = {}
    try:
        v = vci_market(d["index"]["ref"], d["index"]["value"], day)
    except Exception as e:
        print("Vietcap bảng giá lỗi:", e)
    for k in ("contrib", "foreign", "industries", "lagging", "breadth"):
        if k == "breadth" and phien == "giua":
            continue
        if v.get(k):
            d[k] = v[k]
        elif m.get(k):
            d[k] = m[k]
    for s, x in v.get("pct", {}).items():  # % giá Vietcap cho mã VNDirect còn thiếu
        if s in d["pct"] and not isinstance(d["pct"][s], (int, float)):
            d["pct"][s] = x
    for k in ("industries", "lagging"):
        d[k] = [[ten_nganh(t), x] for t, x in d.get(k) or []]
    br = d.get("breadth")
    if br is not None and not all(isinstance(br.get(k), int) for k in ("up", "down", "flat")):
        d.pop("breadth")
    for s, x in (m.get("pct") or {}).items():
        if not isinstance(d["pct"].get(s), (int, float)) and isinstance(x, (int, float)):
            d["pct"][s] = x
    uni = json.loads((folder / "universe.json").read_text("utf8"))["groups"]
    miss = [s for g in uni.values() for s in g if not isinstance(d["pct"].get(s), (int, float))]
    if miss:
        fail(f"thiếu % giá {len(miss)} mã: {miss[:10]}")
    ct = d.get("contrib") or {}
    if len(ct.get("up", [])) < 4 or len(ct.get("down", [])) < 4:
        fail("thiếu kéo/đè chỉ số (cần ít nhất 4 mã mỗi bên)")
    if not isinstance((d.get("foreign") or {}).get("net"), (int, float)):
        fail("thiếu khối ngoại")
    # build.py chỉ cần 2 ngành dẫn dắt khi chỉ số tăng; ngày giảm dùng ngành kéo lùi hoặc mã đè/nâng
    if d["index"]["value"] >= d["index"]["ref"] and len(d.get("industries") or []) < 2:
        fail("thiếu ngành (cần 2 ngành)")
    if not d["deriv"].get("ref") or not d["deriv"].get("price"):
        try:
            px, ref = vn30f(day)
            d["deriv"]["price"] = d["deriv"].get("price") or px
            d["deriv"]["ref"] = d["deriv"].get("ref") or ref
        except Exception as e:
            print("DNSE VN30F lỗi:", e)
        if not d["deriv"].get("ref") or not d["deriv"].get("price"):
            fail("thiếu giá hoặc tham chiếu VN30F")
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
    d["source"] = "VNDirect, Vietcap, DNSE"
    d["contrib_source"] = "Vietcap"
    d.pop("phien", None)
    d.pop("provisional", None)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf8")
    print(f"OK {path} · khớp {cur:.0f} · hôm qua {prev:.0f} · TB1T {mo:.0f}")


if __name__ == "__main__":
    main()
