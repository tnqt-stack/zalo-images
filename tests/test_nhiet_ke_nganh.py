"""Ảnh 8:15: tỷ trọng, giai đoạn của Nhiệt kế; tín hiệu mã qua hai phiên HNX nghỉ giao dịch 24 và 25/12/2026.
Mọi mã và số trong file này là số giả."""
import contextlib
import importlib.util
import io
from pathlib import Path
import re
import unittest

_spec = importlib.util.spec_from_file_location(
    "nhiet_ke_nganh_build", Path(__file__).resolve().parent.parent / "nhiet-ke-nganh" / "build.py")
nk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nk)

NGAY = ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28"]
M, T, Y, O = 0, 1, 2, None  # Mạnh, Trung bình, Yếu, ô trống
SAN_HOSE = {"AAA": [M, M, M, M, M], "BBB": [Y, Y, M, M, Y], "CCC": [M, M, T, T, M], "DDD": [Y, Y, Y, Y, Y]}
SAN_HNX = {"HAA": [M, M, O, O, M], "HBB": [Y, Y, O, O, M], "HCC": [M, M, O, O, Y], "HDD": [T, T, O, O, T]}


VUNG = [(1, "Phòng thủ", 0), (2, "Thận trọng", 35), (3, "Trung tính", 44), (4, "Tích cực", 60), (5, "Rất tích cực", 75)]
TEN_CU = ["Phòng thủ", "Thận trọng", "Tích cực", "Rất tích cực"]


def nhiet_ke(phien="2026-12-24", diem=50.0, vung=3, tuan=(), chot=None, vung_chot=None, moi=None):
    """nhiet-ke.json giả. tuan: [(ngày, vùng, tham khảo)] cũ trước, dòng cuối là tuần đang chạy.
    Có chot thì là dạng mới: alloc có chot, zone_chot, equity_weha và chuỗi có equity_weha."""
    tuan = list(tuan) or [("2026-12-18", vung, 50), (phien, vung, 50)]
    weha = [0 if v <= 2 else e for _, v, e in tuan]
    k = [d for d, _, _ in tuan].index(chot) if chot in [d for d, _, _ in tuan] else -1
    so = dict(date=phien, score=diem, zone=vung, regime=VUNG[vung - 1][1],
              zones=[dict(zone=z, name=t, lo=lo) for z, t, lo in reversed(VUNG)],
              alloc=dict(equity=tuan[k][2], bonds=31, gold=11, cash=8),
              history={x: dict(score=50.0) for x in ("week", "month", "quarter")},
              backtest=dict(series=dict(dates=[d for d, _, _ in tuan], zone=[v for _, v, _ in tuan], equity=[e for _, _, e in tuan])),
              stats=dict(regime_3m=dict(vni_3m=9.9, hit_3m=99, since="2020"), stocks_up_3m=99),
              regime_horizons=dict(regimes=[dict(zone=z, h={"3m": dict(n=n, vni=v, hit=h, up=u)}) for z, n, v, h, u in
                                            [(5, 10, 12.0, 90, 80), (4, 30, 8.0, 80, 60), (3, 100, 3.0, 60, 50), (2, 30, -2.0, 50, 40), (1, 10, -6.0, 20, 30)]]))
    if chot:
        so["alloc"] |= dict(chot=chot, zone_chot=vung_chot, equity_weha=weha[k])
        so["backtest"]["series"]["equity_weha"] = weha
    return so | (moi or {})


def dung(raw, th=None):
    """(html, lời bình) của một nhiet-ke.json giả"""
    nganh = [dict(nganh=f"Ngành {i}", hang=i, hang_truoc=i, diem=60.0, de_xuat="Tham gia") for i in range(1, 23)]
    ls = dict(ngay=NGAY, tin_hieu_ma=["Mạnh", "Trung bình", "Yếu"], tin_hieu_nganh=["Tham gia", "Nắm giữ", "Quan sát", "Rời bỏ"],
              ma=dict(AAA=[[50, 0, 0, 0, 0]] * 5))
    with contextlib.redirect_stdout(io.StringIO()):
        return nk.dung(nk.doc_nhiet_ke(raw), nganh, [dict(ma="AAA", nganh_de_xuat="Ngành 1", th_ma="Yếu", diem=50.0)], ls, th, dict(AAA=10))


def chu(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.split("</style>")[1])).replace(" ;", ";").replace(" ,", ",").replace(" .", ".")


def o_ty_trong(html):
    return chu("</style>" + html.split("Tỷ trọng cổ phiếu</div>")[1].split('<div class="stat-tile')[0]).strip()


def anh(phien, tin_hieu, vu_tru=None):
    """Dựng ảnh tới `phien`; trả {số Mạnh, mẫu số, số Mạnh phiên trước, mới lên, mất, html}."""
    k = NGAY.index(phien) + 1
    ls = dict(ngay=NGAY[:k], tin_hieu_ma=["Mạnh", "Trung bình", "Yếu"],
              tin_hieu_nganh=["Tham gia", "Nắm giữ", "Quan sát", "Rời bỏ"],
              ma={s: [None if t is None else [50, 0, t, 0, 0] for t in v[:k]] for s, v in tin_hieu.items()})
    vutru = [dict(ma=s, nganh_de_xuat="Ngành 1", th_ma="Yếu", diem=50.0) for s in (vu_tru or tin_hieu)]
    nganh = [dict(nganh=f"Ngành {i}", hang=i, hang_truoc=i, diem=60.0, de_xuat="Tham gia") for i in range(1, 23)]
    m = nk.doc_nhiet_ke(nhiet_ke(phien))
    with contextlib.redirect_stdout(io.StringIO()):
        html, _ = nk.dung(m, nganh, vutru, ls, None, {s: 10 for s in tin_hieu})
    manh, mau = re.search(r'<div class="stat-value">(\d+)<span class="unit">/(\d+) mã', html).groups()
    the = html.split('<div class="card dsc">')
    return dict(manh=int(manh), mau=int(mau), truoc=int(re.search(r"Phiên trước (\d+) mã", html)[1]), html=html,
                moi=re.findall(r'"dr-m">(\w+)<', the[1]), mat=re.findall(r'"dr-m">(\w+)<', the[2]))


class HaiPhienNghi(unittest.TestCase):
    def so(self, a, manh, mau, truoc, moi, mat):
        self.assertEqual((a["manh"], a["mau"], a["truoc"]), (manh, mau, truoc))
        self.assertEqual((sorted(a["moi"]), sorted(a["mat"])), (moi, mat))

    def test_phien_nghi_o_trong_khong_phai_mat_manh(self):
        # Chỉ 4 mã có nhãn phiên 24/12; HAA, HCC đang Mạnh thì nghỉ, không bị đếm là hết Mạnh
        self.so(anh("2026-12-24", SAN_HOSE | SAN_HNX), 2, 4, 2, ["BBB"], ["CCC"])
        self.so(anh("2026-12-25", SAN_HOSE | SAN_HNX), 2, 4, 2, [], [])

    def test_ma_roi_vu_tru_cho_cung_mot_ket_qua(self):
        for phien in NGAY[2:4]:
            trong, roi = (anh(phien, SAN_HOSE | SAN_HNX, v) for v in (None, list(SAN_HOSE)))
            for k in ("manh", "mau", "truoc", "moi", "mat"):
                self.assertEqual(trong[k], roi[k])

    def test_ngay_quay_lai_so_voi_nhan_gan_nhat_cua_chinh_ma_do(self):
        # HAA Mạnh từ trước kỳ nghỉ nên không phải mới lên; HBB mới lên thật; HCC mất Mạnh thật
        self.so(anh("2026-12-28", SAN_HOSE | SAN_HNX), 4, 8, 4, ["CCC", "HBB"], ["BBB", "HCC"])

    def test_nguon_lap_lai_nhan_cu_thi_ngay_quay_lai_y_het(self):
        lap = {s: [v[0], v[1], v[1], v[1], v[4]] for s, v in SAN_HNX.items()}
        self.assertEqual(anh("2026-12-28", SAN_HOSE | lap)["html"], anh("2026-12-28", SAN_HOSE | SAN_HNX)["html"])

    def test_ma_moi_vao_vu_tru_van_la_moi_len(self):
        self.so(anh("2026-12-23", {"AAA": [M, M], "EEE": [O, M]}), 2, 2, 1, ["EEE"], [])


T1, T2, T3 = "2026-12-11", "2026-12-18", "2026-12-25"


class TyTrong(unittest.TestCase):
    def test_file_cu_so_voi_dong_ke_cuoi_va_theo_weha_la_0_khi_bat_loi(self):
        html, lb = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 2, 20)]))
        self.assertIn("Nhiệt kế 41.0 điểm, Bất lợi; tỷ trọng cổ phiếu theo WeHa giảm còn 0%, tham khảo 20%", chu(html))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Theo WeHa giảm 50 điểm %, tham khảo giảm 30 điểm % so với tuần trước.")
        self.assertIn("- Nhiệt kế 41.0 điểm, thị trường Bất lợi; tỷ trọng cổ phiếu theo WeHa giảm còn 0%, tham khảo giảm còn 20%.\n", lb)

    def test_file_moi_giua_tuan_van_thay_lan_doi_o_phien_chot(self):
        # Chốt 18/12 đổi từ 50 xuống 20, giữa tuần dòng cuối lặp lại số đang áp dụng: so dòng cuối với dòng kề cuối thì mất lần đổi
        html, _ = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 3, 50), (T2, 2, 20), ("2026-12-24", 2, 20)], chot=T2, vung_chot=2))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Chốt phiên 18/12. Theo WeHa giảm 50 điểm %, tham khảo giảm 30 điểm % so với tuần trước.")

    def test_file_moi_giua_tuan_khong_lay_dong_cuoi_lam_lan_doi(self):
        # Dòng cuối là tuần chưa chốt: 40 ở đó chưa phải tỷ trọng đang áp dụng
        html, lb = dung(nhiet_ke(diem=50.0, vung=3, tuan=[(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 3, 40)], chot=T2, vung_chot=3))
        self.assertEqual(o_ty_trong(html), "50% theo WeHa, bằng mức tham khảo Chốt phiên 18/12, không đổi so với tuần trước.")
        self.assertIn("tỷ trọng cổ phiếu theo WeHa giữ ở 50%, bằng mức tham khảo.\n", lb)

    def test_file_moi_o_dung_phien_chot(self):
        html, _ = dung(nhiet_ke(T3, 41.0, 2, [(T1, 3, 50), (T2, 2, 20), (T3, 2, 20)], T3, 2))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Chốt phiên 25/12, không đổi so với tuần trước.")

    def test_ra_khoi_bat_loi_hai_so_bang_nhau_nhung_doi_khac_nhau(self):
        html, lb = dung(nhiet_ke(T3, 47.0, 3, [(T2, 2, 20), (T3, 3, 20)], T3, 3))
        self.assertIn("Trung tính; tỷ trọng cổ phiếu theo WeHa tăng lên 20%", chu(html))
        self.assertNotIn("tham khảo 20%", chu(html))
        self.assertEqual(o_ty_trong(html), "20% theo WeHa, bằng mức tham khảo Chốt phiên 25/12. Theo WeHa tăng 20 điểm %, tham khảo không đổi so với tuần trước.")
        self.assertIn("theo WeHa tăng lên 20%, bằng mức tham khảo.\n", lb)

    def test_hai_so_bang_nhau_va_doi_nhu_nhau_thi_ghi_mot_lan(self):
        html, _ = dung(nhiet_ke(T3, 65.0, 4, [(T2, 3, 50), (T3, 4, 80)], T3, 4))
        self.assertEqual(o_ty_trong(html), "80% theo WeHa, bằng mức tham khảo Chốt phiên 25/12, tăng 30 điểm % so với tuần trước.")

    def test_cho_chot_thi_tieu_de_khong_noi_tang_giam(self):
        # Điểm vừa lên mà tiêu đề ghi "giảm còn" thì đọc như hôm nay giảm; lần đổi đã ghi ở ô tỷ trọng
        html, lb = dung(nhiet_ke(diem=47.3, vung=3, tuan=[(T1, 4, 100), (T2, 2, 60), ("2026-12-24", 3, 60)], chot=T2, vung_chot=2))
        self.assertIn("Nhiệt kế 47.3 điểm, vẫn Bất lợi; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 60%", chu(html))
        self.assertIn("Theo WeHa giảm 100 điểm %, tham khảo giảm 40 điểm % so với tuần trước.", o_ty_trong(html))
        self.assertIn("theo lần chốt phiên 18/12: theo WeHa giảm còn 0%, tham khảo giảm còn 60%.\n", lb)
        html, _ = dung(nhiet_ke(diem=47.3, vung=3, tuan=[(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 3, 20)], chot=T2, vung_chot=2))
        self.assertIn("vẫn Bất lợi; tỷ trọng cổ phiếu theo WeHa giữ 0%, tham khảo 20%", chu(html))

    def test_file_co_so_theo_weha_thi_lay_so_do_khong_tu_suy(self):
        raw = nhiet_ke(diem=50.0, vung=3, tuan=[(T1, 3, 60), (T2, 3, 60), ("2026-12-24", 3, 60)], chot=T2, vung_chot=3)
        raw["alloc"]["equity_weha"], raw["backtest"]["series"]["equity_weha"] = 45, [55, 45, 45]
        html, _ = dung(raw)
        self.assertIn("Trung tính; tỷ trọng cổ phiếu theo WeHa giảm còn 45%, tham khảo 60%", chu(html))
        self.assertEqual(o_ty_trong(html), "45% theo WeHa 60% tham khảo Chốt phiên 18/12. Theo WeHa giảm 10 điểm %, tham khảo không đổi so với tuần trước.")

    def test_khong_tim_thay_tuan_truoc_thi_khong_noi_doi_hay_giu(self):
        for tuan, chot in ([(T2, 2, 20), ("2026-12-24", 2, 20)], T2), ([(T1, 2, 20), ("2026-12-24", 2, 20)], T2):
            html, lb = dung(nhiet_ke(diem=41.0, vung=2, tuan=tuan, chot=chot, vung_chot=2))
            self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Chốt phiên 18/12.")
            self.assertIn("Bất lợi; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 20%", chu(html))
            self.assertIn("tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 20%.\n", lb)

    def test_so_chot_hong_thi_doc_nhu_file_cu(self):
        tuan = [(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 2, 20)]
        goc = dung(nhiet_ke(diem=41.0, vung=2, tuan=tuan))
        for hong in (dict(chot="2026-12-31", zone_chot=2), dict(chot=T2), dict(chot=None, zone_chot=None), dict(chot=T2, zone_chot=9)):
            raw = nhiet_ke(diem=41.0, vung=2, tuan=tuan)
            raw["alloc"] |= hong
            self.assertEqual(dung(raw), goc, hong)

    def test_khong_con_trai_phieu_vang_tien_mat(self):
        for html in dung(nhiet_ke()), dung(nhiet_ke(chot="2026-12-18", vung_chot=3)):
            for x in ("Trái phiếu", "Vàng", "Tiền mặt", "tiền gửi", "31%", "11%"):
                self.assertNotIn(x, chu(html[0]) + html[1])


class GiaiDoan(unittest.TestCase):
    def test_chi_dung_ba_ten(self):
        for vung, diem, ten in (1, 20.0, "Bất lợi"), (2, 40.0, "Bất lợi"), (3, 50.0, "Trung tính"), (4, 65.0, "Thuận lợi"), (5, 90.0, "Thuận lợi"):
            for chot in (None, "2026-12-18"):
                html, lb = dung(nhiet_ke(diem=diem, vung=vung, chot=chot, vung_chot=chot and vung))
                self.assertIn(f"Nhiệt kế {diem} điểm, {ten};", chu(html))
                self.assertIn(f"thị trường {ten};", lb)
                for x in TEN_CU:
                    self.assertNotIn(x, chu(html) + lb)

    def test_thang_ba_doan_va_moc_dat_theo_diem(self):
        html, _ = dung(nhiet_ke(diem=52.0, vung=3))
        self.assertEqual(re.findall(r'<div class="(on)?">([^<]+)<span>([^<]+)</span>', html),
                         [("", "Bất lợi", "0–44"), ("on", "Trung tính", "44–60"), ("", "Thuận lợi", "60–100")])
        self.assertIn('<i class="z-mid on"><b class="zs-mk" style="left:50.0%">', html)

    def test_moc_o_100_diem_khong_tran_khoi_thang(self):
        self.assertIn('style="left:98.5%"', dung(nhiet_ke(diem=100.0, vung=5))[0])

    def test_lich_su_gop_theo_so_tuan_cua_giai_doan_dang_ap_dung(self):
        # Bất lợi: (30 x -2 + 10 x -6) / 40 = -3.0; tăng (30 x 50 + 10 x 20) / 40 = 42.5 thành 43; có lãi (30 x 40 + 10 x 30) / 40 = 37.5 thành 38
        html, _ = dung(nhiet_ke(diem=41.0, vung=2))
        c = chu(html)
        self.assertIn("Lịch sử khi thị trường Bất lợi -3.0% VN-Index 3 tháng sau, trung bình 38% cổ phiếu HOSE có lãi sau 3 tháng", c)
        self.assertIn("Tính trên các tuần cùng giai đoạn từ 2020; VN-Index chỉ tăng ở 43% số lần.", c)
        # Thuận lợi: (10 x 12 + 30 x 8) / 40 = 9.0; tăng 82.5 thành 83, không còn chữ "chỉ"
        c = chu(dung(nhiet_ke(diem=65.0, vung=4))[0])
        self.assertIn("Lịch sử khi thị trường Thuận lợi +9.0%", c)
        self.assertIn("VN-Index tăng ở 83% số lần.", c)

    def test_giua_tuan_diem_sang_giai_doan_khac(self):
        tuan = [(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 3, 20)]
        html, lb = dung(nhiet_ke(diem=47.3, vung=3, tuan=tuan, chot=T2, vung_chot=2))
        self.assertIn("Nhiệt kế 47.3 điểm, vẫn Bất lợi; tỷ trọng cổ phiếu theo WeHa giữ 0%, tham khảo 20%", chu(html))
        self.assertIn('<span class="badge b-down">Bất lợi</span>', html)
        self.assertIn("Điểm đã sang vùng Trung tính, chờ chốt ở phiên cuối tuần.", chu(html))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Vẫn theo lần chốt phiên 18/12, không đổi so với tuần trước.")
        self.assertIn("- Nhiệt kế 47.3 điểm, đã sang vùng Trung tính nhưng giai đoạn vẫn là Bất lợi; tỷ trọng cổ phiếu vẫn theo lần chốt phiên 18/12: "
                      "theo WeHa giữ ở 0%, tham khảo giữ ở 20%.\n", lb)
        self.assertIn("Lịch sử khi thị trường Bất lợi", chu(html))

    def test_giua_tuan_diem_xuong_bat_loi(self):
        html, lb = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 2, 50)], chot=T2, vung_chot=3))
        self.assertIn("Nhiệt kế 41.0 điểm, vẫn Trung tính; tỷ trọng cổ phiếu theo WeHa giữ 50%", chu(html))
        self.assertIn("tỷ trọng cổ phiếu vẫn theo lần chốt phiên 18/12: theo WeHa giữ ở 50%, bằng mức tham khảo.\n", lb)

    def test_diem_moi_qua_ranh_gioi_chua_toi_moc_doi(self):
        # Vượt ranh giới 44 nhưng chưa tới 46 thì giai đoạn chưa đổi, và không phải đang chờ chốt
        for chot in (None, "2026-12-18"):
            html, lb = dung(nhiet_ke(diem=45.0, vung=2, chot=chot, vung_chot=chot and 2))
            self.assertIn("Nhiệt kế 45.0 điểm, Bất lợi;", chu(html))
            self.assertIn("Từ 46 điểm mới sang Trung tính.", chu(html))
            self.assertNotIn("chờ chốt", chu(html) + lb)
            self.assertNotIn("vẫn", lb)
        # Giữa tuần điểm từng lên quá 46 (vùng đã đổi) rồi lùi lại dưới 46: cũng chưa có gì để chờ chốt
        self.assertNotIn("chờ chốt", chu(dung(nhiet_ke(diem=45.0, vung=3, chot="2026-12-18", vung_chot=2))[0]))
        self.assertIn("Dưới 58 điểm mới về Trung tính.", chu(dung(nhiet_ke(diem=59.0, vung=4))[0]))
        self.assertIn("Dưới 42 điểm mới về Bất lợi.", chu(dung(nhiet_ke(diem=43.0, vung=3))[0]))
        self.assertIn("Từ 62 điểm mới sang Thuận lợi.", chu(dung(nhiet_ke(diem=61.0, vung=3))[0]))
        for diem, vung in (40.0, 2), (50.0, 3), (70.0, 4):
            self.assertNotIn("zs-note", dung(nhiet_ke(diem=diem, vung=vung))[0].split("</style>")[1])

    def test_diem_lam_tron_khong_vuot_moc(self):
        for diem in (45.97, 46.0):      # 46.0 mà vùng chưa đổi: điểm gốc còn thiếu một chút
            self.assertIn("Nhiệt kế 45.9 điểm, Bất lợi;", chu(dung(nhiet_ke(diem=diem, vung=2))[0]))
        self.assertIn("Nhiệt kế 41.9 điểm, Bất lợi;", chu(dung(nhiet_ke(diem=41.94, vung=2))[0]))
        # Xuống dưới mốc 58 thì không ghi tròn thành 58.0
        self.assertIn("Nhiệt kế 57.9 điểm, vẫn Thuận lợi;", chu(dung(nhiet_ke(diem=57.97, vung=3, chot="2026-12-18", vung_chot=4))[0]))

    def test_o_chien_luoc_bo_khi_trai_giai_doan(self):
        th = lambda gd: dict(giai_doan=dict(giai_doan=gd), chien_luoc=[])
        bl = nhiet_ke(diem=41.0, vung=2)
        self.assertIn("Giai đoạn cho chiến lược", dung(bl, th("bat_loi"))[0])
        html, _ = dung(bl, th("trung_tinh"))
        self.assertNotIn("Giai đoạn cho chiến lược", html)
        self.assertIn('class="kpi k2"', html)

    def test_thieu_truong_thi_dung_ma_5(self):
        for bo in ("date", "score", "zone", "alloc", "backtest", "regime_horizons", "history", "stats", "zones"):
            raw = nhiet_ke()
            del raw[bo]
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                nk.doc_nhiet_ke(raw)
            self.assertEqual(e.exception.code, 5, bo)


if __name__ == "__main__":
    unittest.main()
