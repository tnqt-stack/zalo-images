#!/usr/bin/env python
"""Nhiệt kế thị trường + Ngành dẫn dắt (ảnh ngang WeHa bản sáng) gửi Zalo 8h15 mỗi sáng.
Đọc số gốc trong nguon/ -> kiểm -> HTML -> PNG -> lời bình.

Dùng:
  python build.py                 dựng phiên mới nhất vào nhiet-ke-nganh/<phien>/
  python build.py --thu           dựng thử vào nhiet-ke-nganh/thu/ (đè), bỏ qua kiểm "đã dựng" và "số quá cũ"
  python build.py --force         dựng lại dù thư mục phiên đã có PNG
  python build.py --nguon <dir>   đọc số từ thư mục khác (mặc định nguon/)

Mã thoát: 0 xong (4 dòng cuối PHIEN=, DMY=, PNG=, LOIBINH=) · 3 phiên này đã dựng/gửi ·
4 số hai nguồn chưa cùng phiên hoặc số quá cũ · 5 lỗi dữ liệu/ảnh (thiếu file, JSON hỏng, mã ngoài top 100, font, tràn chữ)."""
import argparse
import asyncio
import datetime as dt
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent
W = 2400
SCALE = 1.75
TOP_N = 100            # mọi mã nêu tên trên ảnh phải thuộc top N theo giá trị giao dịch bình quân 20 phiên
MAX_CU_NGAY = 4        # phiên Nhiệt kế cũ hơn hôm nay quá số ngày này thì không gửi
MAX_LECH_TIN_HIEU = 7  # tin-hieu-weha cũ hơn phiên Nhiệt kế quá số ngày này thì bỏ ô giai đoạn
THU = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
def join_vi(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " và " + items[-1]


# Năm giai đoạn, số 1 tới 5 đúng bằng vùng của nhiet-ke.json (anh Trung chốt lại 26/12/2026). Chép GIAI_DOAN ở functions/_lib/quy-tac.js của website.
# (tên, nhóm quy tắc, từ bao nhiêu điểm thì lên giai đoạn trên, dưới bao nhiêu thì xuống giai đoạn dưới): ranh giới 35, 44, 60, 75 cộng trừ 2 điểm
GD = {1: ("Phòng thủ", "bat_loi", 37, None), 2: ("Thận trọng", "bat_loi", 46, 33), 3: ("Trung tính", "trung_tinh", 62, 42),
      4: ("Tích cực", "thuan_loi", 77, 58), 5: ("Rất tích cực", "thuan_loi", None, 73)}
GD_TEN, GD_NHOM = ({z: x[i] for z, x in GD.items()} for i in (0, 1))
# Quy tắc và số của chiến lược theo ba nhóm: nhóm chỉ để máy đọc, chữ trên ảnh luôn là tên năm giai đoạn
NHOM_TEN = {g: join_vi([GD_TEN[z] for z in GD if GD_NHOM[z] == g]) for g in ("bat_loi", "trung_tinh", "thuan_loi")}
MOC_NHOM = {"bat_loi": (GD[2][2],), "trung_tinh": GD[3][2:], "thuan_loi": (GD[4][3],)}  # mốc đổi nhóm
NHOM_Z = {"bat_loi": "down", "trung_tinh": "mid", "thuan_loi": "up"}
GD_CLS = {"thuan_loi": "gd-up", "trung_tinh": "gd-mid", "bat_loi": "warn"}

# tín hiệu -> lớp màu (t-* thẻ ngành, b-* huy hiệu, v-* chữ số)
SIG = {"Tham gia": "up", "Mạnh": "up", "Nắm giữ": "mid", "Trung bình": "mid",
       "Quan sát": "obs", "Rời bỏ": "down", "Yếu": "down"}


def die(code, msg):
    print(f"DUNG ({code}): {msg}", file=sys.stderr)
    sys.exit(code)


def load(p):
    if not p.exists():
        die(5, f"thiếu file nguồn {p}")
    try:
        return json.loads(p.read_text("utf8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        die(5, f"JSON hỏng {p.name}: {e}")


def hom_nay_vn():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    except Exception:
        return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).date()


def n(x, d=0, sign=False):
    s = f"{abs(x):,.{d}f}"  # WeHa: 12,345.6; số âm dấu "-" thường
    pre = ("+" if x > 0 else "-" if x < 0 else "") if sign else ("-" if x < 0 else "")
    return pre + s


def ud(x):
    return "up" if x > 0 else "down" if x < 0 else "flat"


def tron(x, le=0):
    """Làm tròn nửa lên như website, để hai nơi không lệch nhau một đơn vị"""
    return math.floor(x * 10 ** le + 0.5) / 10 ** le


def scale(nguong, diem, gd):
    """Thang năm giai đoạn rộng bằng nhau. Đoạn sáng là giai đoạn đang áp dụng, mốc đặt theo điểm: hai chỗ khác nhau
    khi điểm mới qua ranh giới chưa tới 2 điểm, hoặc giữa tuần còn chờ chốt."""
    bounds = [lo for _, lo in nguong] + [100]
    k = max(i for i, (_, lo) in enumerate(nguong) if diem >= lo)
    f = min((diem - bounds[k]) / (bounds[k + 1] - bounds[k]), .985)  # ở đúng 100 điểm vạch vẫn nằm gọn trong thang
    segs, labs = [], []
    for i, (g, lo) in enumerate(nguong):
        mk = f'<b class="zs-mk" style="left:{f * 100:.1f}%"></b>' if i == k else ""
        segs.append(f'<i class="z-{NHOM_Z[GD_NHOM[g]]}{" on" if g == gd else ""}">{mk}</i>')
        labs.append(f'<div class="{"on" if g == gd else ""}">{GD_TEN[g]}<span>{lo}–{bounds[i + 1]}</span></div>')
    return f'<div class="zs"><div class="zs-bar">{"".join(segs)}</div><div class="zs-lab">{"".join(labs)}</div></div>'


def head(no, title, right=""):
    act = f'<div class="actions">{right}</div>' if right else ""
    return f'<div class="section-head"><h2 class="sh"><em>{no}</em>{title}</h2>{act}</div>'


# ---------------------------------------------------------------- đọc số
# Ngày sàn nghỉ từ thứ Hai đến thứ Sáu, chép NGHI ở functions/_lib/trang-thai.js của website. Chỉ dùng cho nhiet-ke.json dạng cũ, chưa có sổ chốt tuần
NGHI = [("2027-01-01", "2027-01-01"), ("2027-02-04", "2027-02-10"), ("2027-04-16", "2027-04-16"), ("2027-04-30", "2027-05-03"),
        ("2027-07-27", "2027-07-27"), ("2027-09-02", "2027-09-03"), ("2027-11-24", "2027-11-24")]


def da_chot_tuan(phien, gio):
    """File dạng cũ: phien là phiên cuối của tuần, và file dựng từ 17:30 (gio dạng 'HH:MM dd/mm/yyyy') nên vùng của phiên là nhãn vừa chốt"""
    g = re.fullmatch(r"(\d\d:\d\d) (\d\d)/(\d\d)/(\d{4})", gio or "")
    if g and f"{g[4]}-{g[3]}-{g[2]}" == phien and g[1] < "17:30":
        return False
    d = dt.date.fromisoformat(phien) + dt.timedelta(1)
    while d.weekday() < 5:
        if not any(tu <= d.isoformat() <= den for tu, den in NGHI):
            return False
        d += dt.timedelta(1)
    return True


def doc_nhiet_ke(nk):
    """nhiet-ke.json, cả dạng cũ lẫn dạng có sổ chốt tuần, thành số cho ảnh. Giai đoạn chỉ đổi ở phiên cuối tuần, giữa tuần điểm chạy tiếp.
    Dạng mới: giai đoạn và tỷ trọng theo alloc.chot, vùng lúc đó là alloc.zone_chot.
    Dạng cũ: giữa tuần lấy giai đoạn ở dòng kề cuối của chuỗi tuần, tức tuần đã chốt gần nhất; tỷ trọng tham khảo theo từng phiên."""
    try:
        phien, a, s = nk["date"], nk["alloc"], nk["backtest"]["series"]
        dt.date.fromisoformat(phien)
        if nk["zone"] not in GD:
            raise ValueError(f"vùng lạ {nk['zone']!r}")
        chot = a.get("chot") if a.get("zone_chot") in range(1, 6) and str(a.get("chot") or "9") <= phien else None
        giua = not chot and len(s["dates"]) > 1 and s["dates"][-1] == phien and not da_chot_tuan(phien, nk.get("generated"))
        gd = a["zone_chot"] if chot else s["zone"][-2] if giua else nk["zone"]

        def hai(gd_, tk, weha):
            """(theo WeHa, tham khảo). File chưa ghi số theo WeHa thì 0 ở Phòng thủ, Thận trọng, bằng tham khảo ở ba giai đoạn kia"""
            return (weha if weha is not None else 0 if GD_NHOM[gd_] == "bat_loi" else tk), tk
        nay = hai(gd, a["equity"], a.get("equity_weha"))
        k = (s["dates"].index(chot) if chot in s["dates"] else 0) if chot else len(s["dates"]) - 1  # dòng của tuần đang áp dụng
        truoc = hai(s["zone"][k - 1], s["equity"][k - 1], s["equity_weha"][k - 1] if s.get("equity_weha") else None) if k else None
        if not truoc:
            print(f"Không so được với tuần trước: phiên chốt {chot} không có dòng liền trước trong backtest.series")

        # Giai đoạn của riêng phiên: đi qua từng mốc mà điểm đã tới. Mới qua ranh giới, chưa tới mốc thì chưa có gì để chờ chốt
        goc, ngay = nk["score"], gd
        while GD[ngay][2] and goc >= GD[ngay][2] and nk["zone"] > ngay:
            ngay += 1
        while GD[ngay][3] and goc < GD[ngay][3] and nk["zone"] < ngay:
            ngay -= 1
        if giua and ngay != gd:  # dạng cũ, chờ chốt: tham khảo đã chạy theo điểm mới, nói tăng giảm so với tuần trước thì đọc như đã đổi tỷ trọng
            truoc = None
        # Điểm một số lẻ, như website: còn dưới mốc mà làm tròn thành đạt mốc thì ghi dưới mốc 0.1
        diem = tron(goc, 1)
        if GD[ngay][2] and goc >= GD[ngay][2]:  # file đã làm tròn sẵn đúng bằng mốc, vùng chưa đổi: điểm gốc còn thiếu một chút
            diem = round(GD[ngay][2] - 0.1, 1)
        elif any(m and goc < m <= diem for m in (*GD[gd][2:], *GD[ngay][2:], *MOC_NHOM[GD_NHOM[gd]])):
            diem = math.floor(goc * 10) / 10

        nguong = sorted((z["zone"], z["lo"]) for z in nk["zones"])
        if [z for z, _ in nguong] != list(GD):
            raise ValueError("zones không đủ năm vùng")
        h = next(r["h"]["3m"] for r in nk["regime_horizons"]["regimes"] if r["zone"] == gd)  # lịch sử 3 tháng sau của giai đoạn đang áp dụng
        return dict(phien=phien, diem=diem, gd=gd, ngay=ngay, chot=chot, nay=nay, truoc=truoc, nguong=nguong,
                    tuan=nk["history"]["week"]["score"], thang=nk["history"]["month"]["score"], quy=nk["history"]["quarter"]["score"],
                    vni_3m=tron(h["vni"], 1), hit_3m=int(h["hit"]), up_3m=int(h["up"]), tu=nk["stats"]["regime_3m"]["since"])
    except (KeyError, IndexError, TypeError, ValueError, StopIteration, ZeroDivisionError) as e:
        die(5, f"nhiet-ke.json thiếu/sai trường: {e!r}")


def doc_so(nguon):
    m = doc_nhiet_ke(load(nguon / "nhiet-ke.json"))
    nganh = [r for r in load(nguon / "ndd_nganh.json") if r.get("he") == "22 nhóm"]
    vutru = load(nguon / "ndd_vu_tru.json")
    ls = load(nguon / "ndd_lich_su_ma.json")
    if len(nganh) != 22:
        die(5, f"ndd_nganh.json có {len(nganh)} ngành hệ 22 nhóm (cần 22)")
    if not ls.get("ngay") or not ls.get("ma") or not ls.get("tin_hieu_ma") or not ls.get("tin_hieu_nganh"):
        die(5, "ndd_lich_su_ma.json thiếu ngay/ma/tin_hieu_ma/tin_hieu_nganh")
    # tin-hieu-weha: không bắt buộc; thiếu hoặc cũ thì bỏ ô giai đoạn
    th = None
    p_th = nguon / "tin-hieu-weha.json"
    if p_th.exists():
        t = load(p_th).get("trang_thai") or {}
        try:
            lech = (dt.date.fromisoformat(m["phien"]) - dt.date.fromisoformat(t["ngay_so_lieu"])).days
            if lech > MAX_LECH_TIN_HIEU:
                print(f"Bỏ ô giai đoạn: tin-hieu-weha ngày {t['ngay_so_lieu']} cũ hơn phiên {m['phien']} {lech} ngày")
            elif t["giai_doan"]["giai_doan"] not in NHOM_TEN:
                print(f"Bỏ ô giai đoạn: mã nhóm lạ {t['giai_doan']['giai_doan']!r}")
            else:
                th = t
        except (KeyError, TypeError, ValueError) as e:
            print(f"Bỏ ô giai đoạn: tin-hieu-weha thiếu trường {e!r}")
    else:
        print("Bỏ ô giai đoạn: không có tin-hieu-weha.json")
    gt = load(ROOT / "gtgd_tb20.json").get("gtgd_tb20_ty") or die(5, "gtgd_tb20.json thiếu gtgd_tb20_ty")
    return m, nganh, vutru, ls, th, gt


# ---------------------------------------------------------------- dựng HTML + lời bình
def dung(m, nganh, vutru, ls, th, GT):
    THN, THM, LSMA = ls["tin_hieu_nganh"], ls["tin_hieu_ma"], ls["ma"]
    VUMA = {x["ma"] for x in vutru}
    top = sorted((k for k in GT if k in VUMA and GT[k] is not None), key=lambda k: -GT[k])[:TOP_N]
    print(f"TOP{TOP_N}: mã cuối {top[-1]} {GT[top[-1]]}")
    TOP = set(top)

    d = dt.date.fromisoformat(m["phien"])
    dstr = d.strftime("%d/%m/%Y")

    # ---- h1 + hàng Nhiệt kế
    gd, ten_gd, nhom = m["gd"], GD_TEN[m["gd"]], GD_NHOM[m["gd"]]
    (weha, tk), bang = m["nay"], m["nay"][0] == m["nay"][1]
    cho = m["ngay"] != gd  # giữa tuần điểm đã sang giai đoạn khác, tỷ trọng còn theo lần chốt trước
    ngay_chot = m["chot"] and dt.date.fromisoformat(m["chot"]).strftime("%d/%m")

    def doi(i, giu, tang, giam):
        """Chữ cho thay đổi của số thứ i (0 theo WeHa, 1 tham khảo) so với tuần trước; không so được thì trống"""
        if not m["truoc"]:
            return ""
        lech = m["nay"][i] - m["truoc"][i]
        return (giu if lech == 0 else tang if lech > 0 else giam).format(abs(lech))

    dong = ("giữ ", "", "") if cho else ("giữ ", "tăng lên ", "giảm còn ")  # chờ chốt: tăng giảm là chuyện tuần trước, để ở ô tỷ trọng
    h1 = (f'Nhiệt kế <mark>{n(m["diem"], 1)} điểm</mark>, {"vẫn " if cho else ""}{ten_gd}; '
          f'<span class="nb">tỷ trọng cổ phiếu theo WeHa {doi(0, *dong)}{weha}%' + ("" if bang else f", tham khảo {tk}%") + "</span>")
    vung_diem = max(g for g, lo in m["nguong"] if m["diem"] >= lo)
    if cho:
        ghi = f'Điểm đã sang vùng {GD_TEN[m["ngay"]]}, chờ chốt ở phiên cuối tuần.'
    elif vung_diem > gd:
        ghi = f"Từ {GD[gd][2]} điểm mới sang {GD_TEN[gd + 1]}."
    elif vung_diem < gd:
        ghi = f"Dưới {GD[gd][3]} điểm mới về {GD_TEN[gd - 1]}."
    else:
        ghi = ""
    hero = (f'<div class="card-hero"><div class="eyebrow">Điểm thị trường</div>'
            f'<div class="hrow"><div class="display-score">{n(m["diem"], 1)}<small>/100</small></div>'
            f'<span class="badge b-{NHOM_Z[nhom]}">{ten_gd}</span>'
            f'<div class="hist">Tuần trước <span class="hv">{n(m["tuan"], 1)}</span><br>1 tháng trước '
            f'<span class="hv">{n(m["thang"], 1)}</span><br>3 tháng trước <span class="hv">{n(m["quy"], 1)}</span></div></div>'
            f'{scale(m["nguong"], m["diem"], gd)}' + (f'<div class="zs-note">{ghi}</div>' if ghi else "") + '</div>')
    d_weha, d_tk = (doi(i, "không đổi", "tăng {} điểm %", "giảm {} điểm %") for i in (0, 1))
    # Hai số cùng thay đổi như nhau thì nói một lần, khác nhau thì nói riêng từng số
    chung = d_weha if d_weha == d_tk else ""
    rieng = "" if chung or not d_weha else f"Theo WeHa {d_weha}, tham khảo {d_tk} so với tuần trước."
    dau = f'{"Vẫn theo lần chốt" if cho else "Chốt"} phiên {ngay_chot}' if ngay_chot else ""
    if chung:
        chung += " so với tuần trước."
        chg_txt = f"{dau}, {chung}" if dau else chung[0].upper() + chung[1:]
    else:
        chg_txt = " ".join(x for x in (dau and dau + ".", rieng) if x)
    # Chỉ ghi cổ phiếu, không ghi trái phiếu, vàng, tiền mặt (theo quy ước của website mới, 26/12/2026)
    o = lambda so, ten: f'<div><div class="stat-value">{so}%</div><div class="pair-l">{ten}</div></div>'
    hai = o(weha, "theo WeHa, bằng mức tham khảo") if bang else f'<div class="pair">{o(weha, "theo WeHa")}{o(tk, "tham khảo")}</div>'
    t1 = (f'<div class="stat-tile"><div class="stat-label">Tỷ trọng cổ phiếu</div>{hai}'
          f'<div class="stat-sub">{chg_txt}</div></div>')
    t2 = (f'<div class="stat-tile"><div class="stat-label">Lịch sử khi thị trường <strong class="nhan">{ten_gd}</strong></div>'
          f'<div class="pair"><div><div class="stat-value {ud(m["vni_3m"])}">{n(m["vni_3m"], 1, True)}%</div>'
          f'<div class="pair-l">VN-Index 3 tháng sau, trung bình</div></div>'
          f'<div><div class="stat-value">{m["up_3m"]}%</div><div class="pair-l">cổ phiếu HOSE có lãi sau 3 tháng</div></div></div>'
          f'<div class="stat-sub">Tính trên các tuần cùng giai đoạn từ {m["tu"]}; <span class="nb">VN-Index</span> '
          f'{"chỉ " if m["hit_3m"] < 50 else ""}tăng ở {m["hit_3m"]}% số lần.</div></div>')

    # ---- ô giai đoạn cho chiến lược (file tín hiệu ghi theo nhóm; không có số thì bỏ ô)
    t3, gd_dong = "", None
    if th and th["giai_doan"]["giai_doan"] != nhom:  # hai nguồn đổi nhãn lệch ngày nhau: không để một ảnh nói hai giai đoạn
        print(f'Bỏ ô giai đoạn: tin-hieu-weha ghi {NHOM_TEN[th["giai_doan"]["giai_doan"]]}, Nhiệt kế đang là {ten_gd}')
        th = None
    if th:
        cl = th.get("chien_luoc") or []
        if nhom == "bat_loi":
            kv = [c.get("canh_bao", {}).get("bat_loi", {}).get("ky_vong") for c in cl]
            c2 = (f' Cả {len(cl)} chiến lược đều có <span class="am">lãi kỳ vọng âm</span> khi {NHOM_TEN[nhom]}, theo kiểm định lịch sử.'
                  if cl and all(k is not None and k < 0 for k in kv) else "")
            cau1 = "Chưa có chiến lược nào của WeHa phù hợp giai đoạn này."
            gd_dong = f"Thị trường đang ở giai đoạn {ten_gd}, chưa có chiến lược nào của WeHa phù hợp giai đoạn này."
        else:
            hop = [c["ten"] for c in cl if c.get("giai_doan_hop") == nhom]
            c2 = ""
            if hop:
                cau1 = f'Giai đoạn hợp với {join_vi([f"<span class=nb>{x}</span>" for x in hop])}.'
                gd_dong = f"Thị trường đang ở giai đoạn {ten_gd}, hợp với {join_vi(hop)}."
            else:
                cau1 = "Chưa có chiến lược nào của WeHa phù hợp giai đoạn này."
                gd_dong = f"Thị trường đang ở giai đoạn {ten_gd}, chưa có chiến lược nào của WeHa phù hợp giai đoạn này."
        t3 = (f'<div class="stat-tile {GD_CLS[nhom]}"><div class="stat-label">Giai đoạn cho chiến lược</div>'
              f'<div class="stat-value {NHOM_Z[nhom]}">{ten_gd}</div>'
              f'<div class="stat-sub"><span class="w1">{cau1}</span>{c2}</div></div>')
    kpi = f'<section class="kpi {"k3" if t3 else "k2"}">{hero}{t1}{t2}{t3}</section>'

    # ---- 01 top 5 ngành
    rows = sorted(nganh, key=lambda r: r["hang"])  # sort ổn định: đồng hạng giữ thứ tự file
    top5, rest = rows[:5], rows[5:]
    moi_vao = [r["nganh"] for r in top5 if r["hang_truoc"] > 5]
    t01 = (f'Top 5 ngành: {top5[0]["nganh"]} dẫn đầu; '
           + (f'{join_vi(moi_vao)} mới vào top 5' if moi_vao else 'top 5 không đổi so với phiên trước'))

    def bien_dong(r):
        if r["hang"] == r["hang_truoc"]:
            return "Giữ hạng"
        return f'{"▲" if r["hang"] < r["hang_truoc"] else "▼"} từ hạng {int(r["hang_truoc"])}'

    def tieu_bieu(ten):
        """Mã Mạnh của ngành thuộc TOP, giao dịch bình quân 20 phiên lớn nhất (bằng nhau thì điểm cao hơn), tối đa 3."""
        its = sorted((x for x in vutru if x["nganh_de_xuat"] == ten and x["th_ma"] == "Mạnh" and x["ma"] in TOP),
                     key=lambda x: (-(GT.get(x["ma"]) or 0), -x["diem"]))[:3]
        body = ("".join(f'<span><span class="tm">{x["ma"]}</span><span class="td v-up">{n(x["diem"], 1)}</span></span>' for x in its)
                if its else f'<span class="tb3-none">Chưa có mã Mạnh trong top {TOP_N}</span>')
        return f'<div class="tb3"><div class="tb3-l">Mã mạnh tiêu biểu</div><div class="tb3-r{" few" if len(its) < 3 else ""}">{body}</div></div>'
    ng_cards = "".join(
        f'<div class="ngc t-{SIG[r["de_xuat"]]}"><div class="ngc-1"><span class="ngc-h">Hạng {r["hang"]}</span>'
        f'<span class="badge bw-{SIG[r["de_xuat"]]}">{r["de_xuat"]}</span></div>'
        f'<div class="ngc-n">{r["nganh"]}</div>'
        f'<div class="ngc-3"><span class="ngc-v">{n(r["diem"], 1)}</span><span class="ngc-d">{bien_dong(r)}</span></div>'
        f'{tieu_bieu(r["nganh"])}</div>'
        for r in top5)
    s1 = head("01", t01) + f'<div class="g5">{ng_cards}</div>'

    # ---- 02 tín hiệu mã thay đổi trong phiên
    VT = {x["ma"]: x for x in vutru if x["ma"] in TOP}  # danh sách tên mã chỉ trong TOP

    def sig_at(ma, k):
        s_ = LSMA.get(ma)
        # mã có thể có ô trống (None) ở một số phiên, ví dụ mã mới vào hoặc rời vũ trụ theo dõi
        if not s_ or len(s_) < -k or not s_[k] or len(s_[k]) < 3 or s_[k][2] is None:
            return None
        return THM[s_[k][2]]

    def sig_truoc(ma):
        """Nhãn gần nhất trước phiên này của chính mã đó: ô trống khi mã nghỉ giao dịch
        (299 mã HNX nghỉ 24 và 25/12/2026 để chuyển sang HOSE) không có nghĩa là mã hết Mạnh."""
        return next((t for k in range(2, len(LSMA.get(ma) or []) + 1) if (t := sig_at(ma, -k))), None)
    nay = {k: sig_at(k, -1) for k in VT}
    truoc = {k: sig_truoc(k) for k in VT}
    # ô số đếm trên mọi mã theo dõi có nhãn phiên này (không giới hạn top 100); phiên trước đếm trên đúng tập mã đó
    co_nhan = [x["ma"] for x in vutru if sig_at(x["ma"], -1)]
    tong = len(co_nhan)
    so_manh = sum(sig_at(k, -1) == "Mạnh" for k in co_nhan)
    so_manh_truoc = sum(sig_truoc(k) == "Mạnh" for k in co_nhan)

    def xep(ms):
        return sorted((VT[k] for k in ms), key=lambda x: (-(GT.get(x["ma"]) or 0), -x["diem"]))
    len_manh = xep(k for k in VT if nay[k] == "Mạnh" and truoc[k] != "Mạnh")
    mat_manh = xep(k for k in VT if truoc[k] == "Mạnh" and nay[k] not in ("Mạnh", None))

    def ds(label, cls, its):
        if not its:
            body = '<div class="ds-none">Không có mã nào</div>'
        else:
            shown = its if len(its) <= 8 else its[:7]
            nl = len(shown) + (1 if len(its) > 8 else 0)
            last0 = max(0, nl - 2)  # ô không còn ô nào bên dưới thì không kẻ dưới
            cells = [f'<div class="dr{" last" if i >= last0 else ""}"><span class="dr-m">{x["ma"]}</span><span class="dr-d">{n(x["diem"], 1)}</span>'
                     f'<span class="dr-n">{x["nganh_de_xuat"]}</span></div>' for i, x in enumerate(shown)]
            if len(its) > 8:
                cells.append(f'<div class="dr dr-more last">+{len(its) - 7} mã khác</div>')
            body = f'<div class="ds-g">{"".join(cells)}</div>'
        return f'<div class="card dsc"><div class="ds-h"><span class="badge {cls}">{label} · {len(its)}</span></div>{body}</div>'
    tile_m = (f'<div class="stat-tile st-m"><div class="stat-label">Mã có tín hiệu Mạnh</div>'
              f'<div class="stat-value">{so_manh}<span class="unit">/{tong} mã</span></div>'
              f'<div class="stat-sub">Phiên trước {so_manh_truoc} mã</div></div>')
    s2 = (head("02", f"Tín hiệu mã trong top {TOP_N}: {len(len_manh)} mã mới lên Mạnh, {len(mat_manh)} mã mất Mạnh",
               f"<span>Top {TOP_N} mã giao dịch nhiều nhất · so với phiên trước</span>")
          + f'<div class="g02">{tile_m}{ds("Mới lên Mạnh", "b-up", len_manh)}{ds("Mất tín hiệu Mạnh", "b-down", mat_manh)}</div>')

    # ---- dải các ngành còn lại
    grp = []
    for sig in THN:
        its = [r for r in rest if r["de_xuat"] == sig]
        if its:
            grp.append(f'<div class="rg"><span class="badge b-{SIG[sig]}">{sig} · {len(its)}</span><div class="rg-l">'
                       + "".join(f'<span class="ri">{r["nganh"]} <span class="rv v-{SIG[sig]}">{n(r["diem"], 1)}</span></span>' for r in its)
                       + '</div></div>')
    s3 = f'<div class="tag tag-rest">{len(rest)} ngành còn lại</div><div class="card restc">{"".join(grp)}</div>'

    css = (ROOT / "style.css").read_text("utf8")
    thu = THU[d.weekday()]
    foot_r = (f'<span>Nguồn: Nhiệt kế thị trường, Ngành dẫn dắt và Tín hiệu WeHa, số sau phiên {dstr}.</span>'
              '<span>Mô hình định lượng, không phải khuyến nghị đầu tư. Backtest là mô phỏng quá khứ.</span>')
    html = f'''<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Nhiệt kế và Ngành dẫn dắt {dstr}</title><style>{css}</style></head><body><main class="canvas">
<header class="top"><div class="brand"><b>WeHa - Wealth and Happiness</b><span>Sau phiên · {thu}, {dstr}</span></div><img src="../assets/logo.png" alt="WeHa"></header>
<div class="tag tag-top">Nhiệt kế thị trường · Ngành dẫn dắt</div>
<h1 class="h1">{h1}</h1>
{kpi}
<section class="sec">{s1}</section>
<section class="sec sec-rest">{s3}</section>
<section class="sec sec2">{s2}</section>
<p class="xem-them">Chi tiết tham khảo tại <span>weha.com.vn</span></p>
<footer class="foot"><div><b>WeHa - Wealth and Happiness</b> · weha.com.vn<br>Kỷ luật đầu tư bằng dữ liệu</div>
<div class="r">{foot_r}</div></footer>
</main></body></html>'''

    # luật top 100: mọi mã nêu tên trên ảnh
    ma_tren_anh = sorted(set(re.findall(r'class="(?:tm|dr-m)">([A-Z0-9]{3})<', html)))
    ngoai = [x for x in ma_tren_anh if x not in TOP]
    print("Mã trên ảnh:", ", ".join(ma_tren_anh) or "(không)")
    if ngoai:
        die(5, f"mã ngoài top {TOP_N} lọt vào ảnh: {ngoai}")

    # ---- lời bình (mẫu tin bot: câu mở đầu, dòng trống, mỗi câu một dòng "- ")
    lb = [f'Em gửi mọi người Nhiệt kế thị trường và Ngành dẫn dắt sau phiên {d.strftime("%d/%m")} ạ.', ""]
    dong = ("giữ ở ", "tăng lên ", "giảm còn ")
    hai = f"theo WeHa {doi(0, *dong)}{weha}%, " + ("bằng mức tham khảo" if bang else f"tham khảo {doi(1, *dong)}{tk}%")
    lb.append(f'- Nhiệt kế {n(m["diem"], 1)} điểm, '
              + (f'đã sang vùng {GD_TEN[m["ngay"]]} nhưng giai đoạn vẫn là {ten_gd}; tỷ trọng cổ phiếu ' + (f"vẫn theo lần chốt phiên {ngay_chot}: " if ngay_chot else "")
                 if cho else f"thị trường {ten_gd}; tỷ trọng cổ phiếu ") + hai + ".")
    # Anh Trung chốt 20/11/2026: lời bình chỉ 3 gạch đầu dòng (Nhiệt kế, Top 5 ngành, link); phần còn lại đã có trên ảnh
    lb.append(f'- Top 5 ngành: {", ".join(r["nganh"] for r in top5)}.')
    lb.append("- Chi tiết tham khảo tại weha.com.vn.")
    return html, "\n".join(lb) + "\n"


# ---------------------------------------------------------------- chụp ảnh
JS_OVER = """[...document.querySelectorAll('body *')].filter(e=>e.scrollWidth>e.clientWidth+1 && e.clientWidth>0)
 .map(e=>(e.className||e.tagName)+' | '+e.textContent.trim().slice(0,40))"""


def compress(png):
    """Nén PNG về 256 màu để dưới mức 2 MB của Zalo (ảnh trên 2 MB bị từ chối mã 424).
    Chạy trong tiến trình Python riêng: Pillow có sẵn trên máy cloud bị hỏng, cài lại xong phải nạp mới."""
    code = ("import sys; from PIL import Image; p = sys.argv[1]; "
            "Image.open(p).convert('RGB').quantize(256, method=Image.Quantize.MEDIANCUT).save(p, optimize=True)")
    before = png.stat().st_size
    if subprocess.run([sys.executable, "-c", code, str(png)], capture_output=True).returncode:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "pillow"], capture_output=True)
        r = subprocess.run([sys.executable, "-c", code, str(png)], capture_output=True, text=True)
        if r.returncode:
            die(6, "không nén được ảnh bằng Pillow: " + r.stderr[-500:])
    after = png.stat().st_size
    print(f"Nén ảnh: {before / 1e6:.2f} -> {after / 1e6:.2f} MB")
    if after > 1_900_000:
        die(6, f"ảnh vẫn nặng {after} byte, quá mức 2 MB của Zalo")


async def _shot(html_path, png):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        exe = "/opt/pw-browsers/chromium"
        b = await pw.chromium.launch(**({"executable_path": exe, "args": ["--no-sandbox"]} if pathlib.Path(exe).exists() else {}))
        ctx = await b.new_context(viewport={"width": W, "height": 1350}, device_scale_factor=SCALE)
        p = await ctx.new_page()
        await p.goto(html_path.resolve().as_uri())
        await p.evaluate("document.fonts.ready")
        await p.wait_for_timeout(400)
        bad = await p.evaluate("[...document.fonts].filter(f=>f.status!='loaded').map(f=>f.family)")
        h = await p.evaluate("document.documentElement.scrollHeight")
        sw = await p.evaluate("document.documentElement.scrollWidth")
        over = await p.evaluate(JS_OVER)
        await p.screenshot(path=str(png), full_page=True)
        await b.close()
    return bad, h, sw, over


def shot(html_path, png):
    tmp = ROOT / ".tmp" / "chromium"
    if os.name == "nt":  # Windows: không để Chromium ghi tạm lên ổ C
        tmp.mkdir(parents=True, exist_ok=True)
        for k in ("TEMP", "TMP", "TMPDIR"):
            os.environ[k] = str(tmp)
    try:
        bad, h, sw, over = asyncio.run(_shot(html_path, png))
    finally:
        if os.name == "nt":
            shutil.rmtree(tmp, ignore_errors=True)
            try:
                tmp.parent.rmdir()  # chỉ xóa .tmp khi trống
            except OSError:
                pass
    print(f"Ảnh {png.name}: {round(W * SCALE)}x{round(h * SCALE)}px, CSS {W}x{h}")
    loi = []
    if bad:
        loi.append(f"font chưa tải: {bad}")
    if sw > W:
        loi.append(f"tràn ngang: rộng {sw}")
    if over:
        loi.append(f"chữ tràn: {over}")
    if loi:
        png.unlink(missing_ok=True)
        die(5, "; ".join(loi))
    compress(png)


# ---------------------------------------------------------------- main
def main():
    for st in (sys.stdout, sys.stderr):  # in tiếng Việt được cả trên console Windows
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Ảnh Nhiệt kế + Ngành dẫn dắt (khổ ngang) cho Zalo")
    ap.add_argument("--thu", action="store_true", help="dựng thử vào thu/, bỏ qua kiểm đã dựng và số quá cũ")
    ap.add_argument("--force", action="store_true", help="dựng lại dù phiên đã có PNG")
    ap.add_argument("--nguon", default=str(ROOT / "nguon"), help="thư mục số nguồn")
    a = ap.parse_args()

    m, nganh, vutru, ls, th, gt = doc_so(pathlib.Path(a.nguon))
    phien = m["phien"]
    if ls["ngay"][-1] != phien:
        die(4, f"số hai nguồn chưa cùng phiên: Nhiệt kế {phien}, Ngành dẫn dắt {ls['ngay'][-1]}")
    cu = (hom_nay_vn() - dt.date.fromisoformat(phien)).days
    if not a.thu and cu > MAX_CU_NGAY:
        die(4, f"số quá cũ: phiên {phien} cách hôm nay {cu} ngày")

    d = dt.date.fromisoformat(phien)
    dmy = d.strftime("%d-%m-%Y")
    out = ROOT / ("thu" if a.thu else phien)
    png = out / f"NhietKe_NganhDanDat_{dmy}.png"
    if not a.thu and not a.force and png.exists():
        die(3, f"phiên này đã dựng/gửi: {png.relative_to(REPO).as_posix()}")

    html, loibinh = dung(m, nganh, vutru, ls, th, gt)
    out.mkdir(exist_ok=True)
    if a.thu:
        for f in out.glob("NhietKe_NganhDanDat_*.png"):
            f.unlink()
    hp = out / "index.html"
    hp.write_text(html, "utf8")
    shot(hp, png)
    lbp = out / "loi-binh.txt"
    lbp.write_text(loibinh, "utf8")
    print(f"PHIEN={phien}")
    print(f"DMY={dmy}")
    print(f"PNG={png.relative_to(REPO).as_posix()}")
    print(f"LOIBINH={lbp.relative_to(REPO).as_posix()}")


if __name__ == "__main__":
    main()
