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


def change_class(value):
    return "up" if value > 0 else "down" if value < 0 else "flat"


def change_bars(rows, vn, industries=False):
    maximum = max(abs(value) for _, value in rows) or 1
    layout = ' style="grid-template-columns:42% 1fr 7em"' if industries else ""
    unit = "%" if industries else ""
    bars = []
    for name, value in rows:
        side, color = ("left", "up-bar") if value >= 0 else ("right", "down-bar")
        width = abs(value) / maximum * 48
        bars.append(f'<div class="ctr"{layout}><span class="sy">{escape(name)}</span>'
                    f'<span class="tr"><i style="{side}:50%;width:{width:.2f}%;background:var(--{color})"></i></span>'
                    f'<span class="chg {change_class(value)} nv">{vn(value, 2, True)}{unit}</span></div>')
    return "".join(bars)


def breadth_card(breadth, vn):
    counts = [breadth.get(key) for key in ("tang", "giam", "dung")]
    if not all(type(n) is int and n >= 0 for n in counts):
        return ""
    up, down, flat = (vn(n) for n in counts)
    scope = escape(breadth.get("pham_vi") or "HOSE")
    return (f'<section><h2 class="sh">Độ rộng thị trường</h2><div class="card wide-card">'
            f'<b>{scope}:</b> <span class="chg up">{up} tăng</span> · '
            f'<span class="chg down">{down} giảm</span> · <span style="color:var(--text-2);font-weight:600">{flat} đứng</span></div></section>')


def foreign_card(foreign, vn):
    parts = []
    net = foreign.get("net")
    if number(net):
        parts.append(f'<p class="ct">Giá trị ròng <span class="chg {change_class(net)}">'
                     f'{vn(net / 1e9, 2, True)} tỷ đồng</span></p>')
    lists = []
    for key, heading in (("buy", "Top mua ròng"), ("sell", "Top bán ròng")):
        rows = (foreign.get(key) or [])[:5]
        if rows:
            values = "".join(f'<div class="sl"><b>{escape(symbol)}</b>'
                             f'<span class="chg {change_class(v)}">{vn(v, 2, True)}</span></div>'
                             for symbol, v in rows)
            lists.append(f'<div><h3 class="ct2">{heading}</h3>{values}</div>')
    if lists:
        parts.append(f'<div class="lrs">{"".join(lists)}</div>')
    if not parts:
        return ""
    return ('<section><h2 class="sh">Khối ngoại HOSE, tỷ đồng</h2>'
            f'<div class="card wide-card">{"".join(parts)}</div></section>')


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
    breadth = breadth_card(data.get("breadth") or {}, vn)
    contrib = data.get("contrib") or {}
    movers = (contrib.get("up") or [])[:5] + (contrib.get("down") or [])[:5]
    impact = (f'<section><h2 class="sh">Kéo / đè chỉ số, điểm</h2>'
              f'<div class="card wide-card">{change_bars(movers, vn)}</div></section>') if movers else ""
    foreign = foreign_card(data.get("foreign") or {}, vn)
    industries = data.get("industries") or []
    sectors = (f'<section><h2 class="sh">Ngành, % thay đổi bình quân</h2>'
               f'<div class="card wide-card">{change_bars(industries, vn, industries=True)}</div></section>') if industries else ""
    details = f'<div class="two">{foreign}{sectors}</div>' if foreign and sectors else foreign + sectors
    sources = [data["source"], *(data.get("source_extra") or {}).values()]
    credit = ", ".join(escape(s) for s in dict.fromkeys(sources) if s)
    short = "" if all((breadth, impact, foreign, sectors)) else " · Bản rút gọn"
    text = f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>{period} {date}</title><style>{css}</style>
<main class="canvas"><header class="top"><div class="brand"><b>WeHa - Wealth and Happiness</b><span>{date}</span></div><img src="{assets}logo.png" alt="WeHa"></header>
<div class="band">{period} · {label} · {data['time']}</div><h1 class="h1">VN-Index {vn(ix['value'],2)} điểm</h1>
<section class="kpi"><div class="card-hero"><div class="eyebrow">So với tham chiếu</div><div class="display-score">{vn(delta,2,True)}</div><div class="hrow">{vn(delta / ix['ref'] * 100,2,True)}%</div></div>{''.join(parts)}</section>
<h2 class="sh">Diễn biến VN-Index</h2><p class="sub">Mẫu 5 phút · đường đứt là tham chiếu {vn(ix['ref'],2)} điểm</p>
<div class="card">{chart(data['series'], ix['ref'])}</div>{breadth}{impact}{details}{heat}
<footer class="foot"><div><b>WeHa - Wealth and Happiness</b> · weha.com.vn</div><div>Nguồn: {credit} · cập nhật {escape(data['asof'])} {date}{short}</div></footer></main></html>"""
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
    png = folder / f"{prefix}_{opt.date:%d-%m-%Y}.png"
    asyncio.run(shot(html, png))
    from PIL import Image
    with Image.open(png) as original:
        if original.width != 1280:
            height = round(original.height * 1280 / original.width)
            scaled = original.convert("RGB").resize((1280, height), Image.Resampling.LANCZOS)
        else:
            return 0
    scaled.quantize(256).save(png, optimize=True)
    print(f"PNG dự phòng: {png.name} · 1280x{height}px")
    return 0
