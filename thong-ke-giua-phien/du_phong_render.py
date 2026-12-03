"""Bản rút gọn dùng chung, chỉ dựng khi build.py nhận --du-phong."""
import argparse
import asyncio
import datetime as dt
from html import escape
import json
import os

from du_phong import number, positive


def chart(series, ref):
    """Giữ khoảng trống khi thiếu nến hoặc nghỉ trưa."""
    levels = [ref] + [v for _, v in series]
    lo, hi = min(levels) - 1, max(levels) + 1
    def minutes(tm):
        h, m = map(int, tm.split(":"))
        return h * 60 + m
    start, end = minutes(series[0][0]), minutes(series[-1][0])
    def x(tm):
        return 90 + (minutes(tm) - start) * 2100 / (end - start)
    def y(v):
        return 245 - 210 * (v - lo) / (hi - lo)
    svg = []
    for v in (min(levels), ref, max(levels)):
        svg.append(f'<line x1="90" x2="2190" y1="{y(v)}" y2="{y(v)}" stroke="var(--border)"/>')
    svg.append(f'<line x1="90" x2="2190" y1="{y(ref)}" y2="{y(ref)}" stroke="var(--gold)" stroke-dasharray="10 8"/>')
    last = None
    for tm, value in series:
        if last and minutes(tm) - minutes(last[0]) == 5:
            svg.append(f'<line x1="{x(last[0])}" y1="{y(last[1])}" x2="{x(tm)}" y2="{y(value)}" stroke="var(--ink)" stroke-width="4"/>')
        svg.append(f'<circle cx="{x(tm)}" cy="{y(value)}" r="3.5" fill="var(--ink)"/>')
        if tm in {"09:15", "10:00", "11:00", "11:30", "13:00", "14:00", "14:45"}:
            svg.append(f'<text x="{x(tm)}" y="292" text-anchor="middle" class="ax">{tm}</text>')
        last = (tm, value)
    for v in sorted(set((min(levels), max(levels)))):
        svg.append(f'<text x="3" y="{y(v)+7}" class="ax">{v:.2f}</text>')
    return '<svg viewBox="0 0 2270 310" role="img" aria-label="VN-Index trong phiên">' + ''.join(svg) + '</svg>'


def render(root, folder, data, vn, heat_style):
    ix = data["index"]
    closed = data["phien"] == "cuoi" and not data["provisional"]
    period = "Thống kê cuối phiên" if data["phien"] == "cuoi" else "Thống kê giữa phiên"
    label = "Đóng cửa" if closed else "Chưa chốt phiên · số phiên sáng" if data["phien"] == "cuoi" else "Chốt phiên sáng"
    date = dt.date.fromisoformat(data["date"]).strftime("%d/%m/%Y")
    assets = os.path.relpath(root / "assets", folder).replace(os.sep, "/") + "/"
    css = (root / "style.css").read_text("utf8").replace("../assets/", assets)
    delta = ix["value"] - ix["ref"]
    parts = []
    def tile(title, v, decimals, unit):
        if number(v):
            parts.append(f'<div class="stat-tile"><div class="stat-label">{title}</div>'
                         f'<div class="stat-value">{vn(v, decimals)}<span class="unit">{unit}</span></div></div>')
    tile("Tham chiếu", ix["ref"], 2, "điểm")
    tile("Thấp nhất", ix["low"], 2, "điểm")
    tile("Cao nhất", ix["high"], 2, "điểm")
    tile("VN30", data["deriv"]["vn30"], 2, "điểm")
    if data["deriv"].get("name"):
        tile(escape(data["deriv"]["name"]), data["deriv"].get("price"), 1, "điểm")
    slot = -1 if closed else 30
    tile("Giá trị khớp lệnh", data["liq"]["curr"][slot], 1, "tỷ đồng")
    tile("Giá trị thỏa thuận", data["liq"]["put_through"], 1, "tỷ đồng")
    volume = data.get("morning_volume")
    if number(volume):
        tile("Khối lượng gồm thỏa thuận", volume / 1e6, 2, "triệu")
    if closed:
        tile("Khớp lệnh phiên trước", data["liq"]["prev"][-1], 1, "tỷ đồng")
        tile("Tổng giá trị giao dịch", data["liq"]["total"]["curr"], 1, "tỷ đồng")
        tile("Tổng giá trị phiên trước", data["liq"]["total"]["prev"], 1, "tỷ đồng")
    groups = json.loads((root / "universe.json").read_text("utf8"))["groups"]
    symbols = sorted(((s, cap) for g in groups.values() for s, cap in g.items()), key=lambda x: -x[1])
    cells = []
    have = 0
    for s, _ in symbols:
        val = data["pct"].get(s)
        if number(val):
            style, text = heat_style(val), vn(val, 2, True) + "%"
            have += 1
        else:
            style, text = "background:var(--surface-soft)", "—"
        cells.append(f'<div class="hc" style="{style}"><b>{escape(s)}</b><span>{text}</span></div>')
    heat = (f'<h2 class="sh">Biến động cổ phiếu · {have}/{len(symbols)} mã có số liệu</h2>'
            f'<p class="sub">Thay đổi so với tham chiếu · dấu gạch biểu thị thiếu dữ liệu</p>'
            f'<div class="card"><div class="hm">{"".join(cells)}</div></div>') if have else ""
    text = f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>{period} {date}</title><style>{css}</style>
<main class="canvas"><header class="top"><div class="brand"><b>WeHa - Wealth and Happiness</b><span>{date}</span></div><img src="{assets}logo.png" alt="WeHa"></header>
<div class="band">{period} · {label} · {data['time']}</div><h1 class="h1">VN-Index {vn(ix['value'],2)} điểm</h1>
<section class="kpi"><div class="card-hero"><div class="eyebrow">So với tham chiếu</div><div class="display-score">{vn(delta,2,True)}</div><div class="hrow">{vn(delta / ix['ref'] * 100,2,True)}%</div></div>{''.join(parts)}</section>
<h2 class="sh">Diễn biến VN-Index</h2><p class="sub">Mẫu 5 phút · đường đứt là tham chiếu {vn(ix['ref'],2)} điểm</p>
<div class="card">{chart(data['series'], ix['ref'])}</div>{heat}
<footer class="foot"><div><b>WeHa - Wealth and Happiness</b> · weha.com.vn</div><div>Nguồn: {escape(data['source'])} · cập nhật {escape(data['asof'])} {date} · Bản rút gọn</div></footer></main></html>"""
    path = folder / "index.html"
    path.write_text(text, encoding="utf8")
    return path


def run(root, phien, shot, vn, heat_style, args):
    p = argparse.ArgumentParser(description="Dựng ảnh rút gọn từ data.json VNDirect")
    p.add_argument("date", type=dt.date.fromisoformat)
    p.add_argument("--thu", action="store_true")
    opt = p.parse_args(args)
    folder = (root / "_du-phong-thu" if opt.thu else root) / opt.date.isoformat()
    try:
        data = json.loads((folder / "data.json").read_text("utf8"))
        if (data["source"] != "VNDirect" or data["date"] != opt.date.isoformat() or data["phien"] != phien
                or type(data["provisional"]) is not bool):
            raise ValueError("sai nguồn, ngày hoặc phiên")
        closed = phien == "cuoi" and not data["provisional"]
        if phien == "cuoi" and not closed and not opt.thu:
            raise ValueError("số chưa chốt chỉ được dựng trong _du-phong-thu")
        end = "14:45" if closed else "11:30"
        if data["time"] != ("15:00" if closed else "11:30") or (phien == "giua" and not data["provisional"]):
            raise ValueError("trạng thái phiên và giờ chốt không khớp")
        dt.time.fromisoformat(data["asof"])
        ix, series = data["index"], data["series"]
        times = [t for t, v in series]
        if (not all(positive(ix[k]) for k in ("ref", "value"))
                or len(times) < (39 if closed else 20) or times != sorted(set(times))
                or times[0] != "09:15" or times[-1] != end or series[-1][1] != ix["value"]
                or any(not positive(v) or dt.time.fromisoformat(t).minute % 5 or
                       not ("09:15" <= t <= "11:30" or (closed and "13:00" <= t <= end)) for t, v in series)):
            raise ValueError("chuỗi chỉ số hoặc tham chiếu không hợp lệ")
        html = render(root, folder, data, vn, heat_style)
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        print(f"DỪNG 4 | {exc}")
        return 4
    prefix = "ThongKeGiuaPhien" if phien == "giua" else "ThongKeCuoiPhien"
    asyncio.run(shot(html, folder / f"{prefix}_{opt.date:%d-%m-%Y}.png"))
    return 0
