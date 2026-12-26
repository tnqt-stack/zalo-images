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
TEN_CU = ["Bất lợi", "Thuận lợi"]  # tên ba nhóm cũ, không được hiện ra ảnh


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
    def test_file_cu_so_voi_dong_ke_cuoi_va_theo_weha_la_0_duoi_trung_tinh(self):
        html, lb = dung(nhiet_ke(T3, 41.0, 2, [(T1, 3, 50), (T2, 3, 50), (T3, 2, 20)]))
        self.assertIn("Nhiệt kế 41.0 điểm, Thận trọng; tỷ trọng cổ phiếu theo WeHa giảm còn 0%, tham khảo 20%", chu(html))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Theo WeHa giảm 50 điểm %, tham khảo giảm 30 điểm % so với tuần trước.")
        self.assertIn("- Nhiệt kế 41.0 điểm, thị trường Thận trọng; tỷ trọng cổ phiếu theo WeHa giảm còn 0%, tham khảo giảm còn 20%.\n", lb)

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

    def test_len_trung_tinh_hai_so_bang_nhau_nhung_doi_khac_nhau(self):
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
        self.assertIn("Nhiệt kế 47.3 điểm, vẫn Thận trọng; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 60%", chu(html))
        self.assertIn("Theo WeHa giảm 100 điểm %, tham khảo giảm 40 điểm % so với tuần trước.", o_ty_trong(html))
        self.assertIn("theo lần chốt phiên 18/12: theo WeHa giảm còn 0%, tham khảo giảm còn 60%.\n", lb)
        html, _ = dung(nhiet_ke(diem=47.3, vung=3, tuan=[(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 3, 20)], chot=T2, vung_chot=2))
        self.assertIn("vẫn Thận trọng; tỷ trọng cổ phiếu theo WeHa giữ 0%, tham khảo 20%", chu(html))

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
            self.assertIn("Thận trọng; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 20%", chu(html))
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
    def test_nam_ten_theo_vung_cua_file(self):
        for vung, diem, ten in (1, 20.0, "Phòng thủ"), (2, 40.0, "Thận trọng"), (3, 50.0, "Trung tính"), (4, 65.0, "Tích cực"), (5, 90.0, "Rất tích cực"):
            for chot in (None, "2026-12-18"):
                html, lb = dung(nhiet_ke(diem=diem, vung=vung, chot=chot, vung_chot=chot and vung))
                self.assertIn(f"Nhiệt kế {diem} điểm, {ten};", chu(html))
                self.assertIn(f"thị trường {ten};", lb)
                self.assertIn(f"Lịch sử khi thị trường {ten} ", chu(html))
                for x in TEN_CU:
                    self.assertNotIn(x, chu(html) + lb)

    def test_theo_weha_0_o_ca_hai_giai_doan_dau(self):
        for vung, diem in (1, 20.0), (2, 40.0):
            self.assertIn("theo WeHa 0%, tham khảo 30%", chu(dung(nhiet_ke(diem=diem, vung=vung, tuan=[("2026-12-24", vung, 30)]))[0]))
        for vung, diem in (3, 50.0), (4, 65.0), (5, 90.0):
            self.assertIn("theo WeHa 30%, bằng mức tham khảo.", dung(nhiet_ke(diem=diem, vung=vung, tuan=[("2026-12-24", vung, 30)]))[1])

    def test_thang_nam_doan_va_moc_dat_theo_diem(self):
        html, _ = dung(nhiet_ke(diem=52.0, vung=3))
        self.assertEqual(re.findall(r'<div class="(on)?">([^<]+)<span>([^<]+)</span>', html),
                         [("", "Phòng thủ", "0–35"), ("", "Thận trọng", "35–44"), ("on", "Trung tính", "44–60"), ("", "Tích cực", "60–75"), ("", "Rất tích cực", "75–100")])
        self.assertIn('<i class="z-mid on"><b class="zs-mk" style="left:50.0%">', html)
        self.assertEqual(re.findall(r'<i class="z-(\w+)', html), ["down", "down", "mid", "up", "up"])

    def test_moc_o_100_diem_khong_tran_khoi_thang(self):
        self.assertIn('style="left:98.5%"', dung(nhiet_ke(diem=100.0, vung=5))[0])

    def test_lich_su_lay_dung_giai_doan_dang_ap_dung(self):
        # Thận trọng lấy dòng của riêng nó, không gộp với Phòng thủ (-6.0%)
        c = chu(dung(nhiet_ke(diem=41.0, vung=2))[0])
        self.assertIn("Lịch sử khi thị trường Thận trọng -2.0% VN-Index 3 tháng sau, trung bình 40% cổ phiếu HOSE có lãi sau 3 tháng", c)
        self.assertIn("Tính trên các tuần cùng giai đoạn từ 2020; VN-Index tăng ở 50% số lần.", c)
        self.assertIn("VN-Index chỉ tăng ở 20% số lần.", chu(dung(nhiet_ke(diem=20.0, vung=1))[0]))
        # Giữa tuần điểm đã lên Tích cực: vẫn là số của giai đoạn đang áp dụng
        self.assertIn("Lịch sử khi thị trường Trung tính +3.0%", chu(dung(nhiet_ke(diem=65.0, vung=4, chot="2026-12-18", vung_chot=3))[0]))

    def test_giua_tuan_diem_sang_giai_doan_khac(self):
        tuan = [(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 3, 20)]
        html, lb = dung(nhiet_ke(diem=47.3, vung=3, tuan=tuan, chot=T2, vung_chot=2))
        self.assertIn("Nhiệt kế 47.3 điểm, vẫn Thận trọng; tỷ trọng cổ phiếu theo WeHa giữ 0%, tham khảo 20%", chu(html))
        self.assertIn('<span class="badge b-down">Thận trọng</span>', html)
        self.assertIn('<i class="z-down on"></i><i class="z-mid"><b class="zs-mk"', html)  # đoạn sáng là giai đoạn đang áp dụng, vạch đặt theo điểm
        self.assertIn("Điểm đã sang vùng Trung tính, chờ chốt ở phiên cuối tuần.", chu(html))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 20% tham khảo Vẫn theo lần chốt phiên 18/12, không đổi so với tuần trước.")
        self.assertIn("- Nhiệt kế 47.3 điểm, đã sang vùng Trung tính nhưng giai đoạn vẫn là Thận trọng; tỷ trọng cổ phiếu vẫn theo lần chốt phiên 18/12: "
                      "theo WeHa giữ ở 0%, tham khảo giữ ở 20%.\n", lb)

    def test_giua_tuan_diem_xuong_giai_doan_duoi(self):
        html, lb = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 2, 50)], chot=T2, vung_chot=3))
        self.assertIn("Nhiệt kế 41.0 điểm, vẫn Trung tính; tỷ trọng cổ phiếu theo WeHa giữ 50%", chu(html))
        self.assertIn("tỷ trọng cổ phiếu vẫn theo lần chốt phiên 18/12: theo WeHa giữ ở 50%, bằng mức tham khảo.\n", lb)

    def test_file_cu_giua_tuan_giu_giai_doan_cua_tuan_da_chot(self):
        # Dạng cũ chưa có sổ chốt: giữa tuần lấy tuần đã chốt gần nhất trong chuỗi, như website. Tham khảo chạy theo từng phiên nên không nói tăng giảm hay theo lần chốt
        html, lb = dung(nhiet_ke(diem=47.3, vung=3, tuan=[(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 3, 40)]))
        self.assertIn("Nhiệt kế 47.3 điểm, vẫn Thận trọng; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 40%", chu(html))
        self.assertIn("Điểm đã sang vùng Trung tính, chờ chốt ở phiên cuối tuần.", chu(html))
        self.assertIn("Lịch sử khi thị trường Thận trọng", chu(html))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 40% tham khảo")
        self.assertIn("- Nhiệt kế 47.3 điểm, đã sang vùng Trung tính nhưng giai đoạn vẫn là Thận trọng; tỷ trọng cổ phiếu theo WeHa 0%, tham khảo 40%.\n", lb)
        html, lb = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 3, 50), (T2, 3, 50), ("2026-12-24", 2, 20)]))
        self.assertIn("vẫn Trung tính; tỷ trọng cổ phiếu theo WeHa 20%", chu(html))
        self.assertIn("giai đoạn vẫn là Trung tính; tỷ trọng cổ phiếu theo WeHa 20%, bằng mức tham khảo.\n", lb)

    def test_file_cu_giua_tuan_diem_chua_qua_moc_van_so_voi_tuan_truoc(self):
        html, _ = dung(nhiet_ke(diem=41.0, vung=2, tuan=[(T1, 2, 20), (T2, 2, 20), ("2026-12-24", 2, 40)]))
        self.assertEqual(o_ty_trong(html), "0% theo WeHa 40% tham khảo Theo WeHa không đổi, tham khảo tăng 20 điểm % so với tuần trước.")
        # Điểm từng lên quá 46 rồi lùi lại dưới 46: vùng của phiên là 3 nhưng tuần đã chốt là 2
        self.assertIn("Nhiệt kế 45.0 điểm, Thận trọng;", chu(dung(nhiet_ke(diem=45.0, vung=3, tuan=[(T2, 2, 20), ("2026-12-24", 3, 20)]))[0]))

    def test_file_cu_o_phien_cuoi_tuan_lay_vung_cua_phien(self):
        def ten(phien, gio=None, truoc=T2):
            raw = nhiet_ke(phien, 47.3, 3, [(truoc, 2, 20), (phien, 3, 20)], moi=dict(generated=gio))
            return "Trung tính" if "điểm, Trung tính;" in chu(dung(raw)[0]) else "vẫn Thận trọng" if "vẫn Thận trọng;" in chu(dung(raw)[0]) else "?"
        self.assertEqual(ten(T3), "Trung tính")
        self.assertEqual(ten(T3, "18:03 25/12/2026"), "Trung tính")
        self.assertEqual(ten(T3, "17:30 25/12/2026"), "Trung tính")
        self.assertEqual(ten(T3, "15:30 25/12/2026"), "vẫn Thận trọng")  # dựng trước 17:30 của chính phiên đó: tuần chưa chốt
        self.assertEqual(ten(T3, "08:00 26/12/2026"), "Trung tính")
        # Tuần ngắn vì nghỉ lễ: phiên cuối tuần không phải thứ Sáu
        self.assertEqual(ten("2026-12-31", truoc=T3), "Trung tính")
        self.assertEqual(ten("2026-12-30", truoc=T3), "vẫn Thận trọng")
        self.assertEqual(ten("2027-02-03", truoc="2027-01-29"), "Trung tính")
        self.assertEqual(ten("2027-11-23", truoc="2027-11-19"), "vẫn Thận trọng")  # nghỉ thứ Tư 24/11, còn thứ Năm và thứ Sáu

    def test_file_cu_khong_co_tuan_truoc_dung_thi_lay_vung_cua_phien(self):
        for tuan in [("2026-12-24", 3, 20)], [(T1, 2, 20), (T2, 2, 20)]:
            self.assertIn("Nhiệt kế 47.3 điểm, Trung tính;", chu(dung(nhiet_ke(diem=47.3, vung=3, tuan=tuan))[0]), tuan)

    def test_giua_tuan_doi_trong_cung_nhom_cung_cho_chot(self):
        for chot, diem, vung, cu, moi in (2, 32.0, 1, "Thận trọng", "Phòng thủ"), (1, 38.0, 2, "Phòng thủ", "Thận trọng"), (4, 78.0, 5, "Tích cực", "Rất tích cực"):
            html, lb = dung(nhiet_ke(diem=diem, vung=vung, chot="2026-12-18", vung_chot=chot))
            self.assertIn(f"Nhiệt kế {diem} điểm, vẫn {cu};", chu(html))
            self.assertIn(f"Điểm đã sang vùng {moi}, chờ chốt ở phiên cuối tuần.", chu(html))
            self.assertIn(f"đã sang vùng {moi} nhưng giai đoạn vẫn là {cu};", lb)

    def test_giua_tuan_diem_qua_hai_giai_doan(self):
        html, _ = dung(nhiet_ke(diem=30.0, vung=1, chot="2026-12-18", vung_chot=3))
        self.assertIn("vẫn Trung tính;", chu(html))
        self.assertIn("Điểm đã sang vùng Phòng thủ, chờ chốt ở phiên cuối tuần.", chu(html))
        self.assertIn("Điểm đã sang vùng Tích cực,", chu(dung(nhiet_ke(diem=63.0, vung=4, chot="2026-12-18", vung_chot=2))[0]))
        # Vùng ghi trong file mới tới Thận trọng thì chỉ nói tới đó
        self.assertIn("Điểm đã sang vùng Thận trọng,", chu(dung(nhiet_ke(diem=34.0, vung=2, chot="2026-12-18", vung_chot=3))[0]))

    def test_giua_tuan_diem_nhay_qua_mot_giai_doan_thi_lay_vung_ghi_trong_file(self):
        # Từ Phòng thủ, 45 điểm đã qua mốc 37 nên giai đoạn sẽ đổi, và đổi thẳng sang vùng của 45 điểm, dù chưa tới mốc 46 của Thận trọng
        for chot, diem, vung, ten in (1, 45.0, 3, "Trung tính"), (2, 61.0, 4, "Tích cực"), (3, 34.0, 1, "Phòng thủ"), (5, 59.0, 3, "Trung tính"):
            self.assertIn(f"Điểm đã sang vùng {ten}, chờ chốt ở phiên cuối tuần.", chu(dung(nhiet_ke(diem=diem, vung=vung, chot="2026-12-18", vung_chot=chot))[0]))

    def test_diem_moi_qua_ranh_gioi_chua_toi_moc_doi(self):
        # Vượt ranh giới 44 nhưng chưa tới 46 thì giai đoạn chưa đổi, và không phải đang chờ chốt
        for chot in (None, "2026-12-18"):
            html, lb = dung(nhiet_ke(diem=45.0, vung=2, chot=chot, vung_chot=chot and 2))
            self.assertIn("Nhiệt kế 45.0 điểm, Thận trọng;", chu(html))
            self.assertIn("Từ 46 điểm mới sang Trung tính.", chu(html))
            self.assertNotIn("chờ chốt", chu(html) + lb)
            self.assertNotIn("vẫn", lb)
        # Giữa tuần điểm từng lên quá 46 (vùng đã đổi) rồi lùi lại dưới 46: cũng chưa có gì để chờ chốt
        self.assertNotIn("chờ chốt", chu(dung(nhiet_ke(diem=45.0, vung=3, chot="2026-12-18", vung_chot=2))[0]))
        self.assertNotIn("chờ chốt", chu(dung(nhiet_ke(diem=43.0, vung=2, chot="2026-12-18", vung_chot=3))[0]))
        for diem, vung, ghi in ((36.0, 1, "Từ 37 điểm mới sang Thận trọng."), (34.0, 2, "Dưới 33 điểm mới về Phòng thủ."), (43.0, 3, "Dưới 42 điểm mới về Thận trọng."),
                                (61.0, 3, "Từ 62 điểm mới sang Tích cực."), (59.0, 4, "Dưới 58 điểm mới về Trung tính."), (76.0, 4, "Từ 77 điểm mới sang Rất tích cực."),
                                (74.0, 5, "Dưới 73 điểm mới về Tích cực.")):
            self.assertIn(ghi, chu(dung(nhiet_ke(diem=diem, vung=vung))[0]))
        for diem, vung in (20.0, 1), (40.0, 2), (50.0, 3), (70.0, 4), (90.0, 5):
            self.assertNotIn("zs-note", dung(nhiet_ke(diem=diem, vung=vung))[0].split("</style>")[1])

    def test_diem_lam_tron_khong_vuot_moc(self):
        for diem in (45.97, 46.0):      # 46.0 mà vùng chưa đổi: điểm gốc còn thiếu một chút
            self.assertIn("Nhiệt kế 45.9 điểm, Thận trọng;", chu(dung(nhiet_ke(diem=diem, vung=2))[0]))
        self.assertIn("Nhiệt kế 41.9 điểm, Thận trọng;", chu(dung(nhiet_ke(diem=41.94, vung=2))[0]))
        self.assertIn("Nhiệt kế 36.9 điểm, Phòng thủ;", chu(dung(nhiet_ke(diem=36.96, vung=1))[0]))
        # Xuống dưới mốc 58 thì không ghi tròn thành 58.0, kể cả khi đang ở Rất tích cực
        for chot, ten in (4, "Tích cực"), (5, "Rất tích cực"):
            self.assertIn(f"Nhiệt kế 57.9 điểm, vẫn {ten};", chu(dung(nhiet_ke(diem=57.97, vung=3, chot="2026-12-18", vung_chot=chot))[0]))

        # Mốc của giai đoạn đang áp dụng, rồi mốc của giai đoạn mà điểm đang ở
        self.assertIn("Nhiệt kế 72.9 điểm, vẫn Rất tích cực;", chu(dung(nhiet_ke(diem=72.97, vung=4, chot="2026-12-18", vung_chot=5))[0]))
        self.assertIn("Nhiệt kế 76.9 điểm, vẫn Trung tính;", chu(dung(nhiet_ke(diem=76.97, vung=4, chot="2026-12-18", vung_chot=3))[0]))
        # Nửa thì làm tròn lên, như website
        self.assertIn("Nhiệt kế 41.3 điểm, Thận trọng;", chu(dung(nhiet_ke(diem=41.25, vung=2))[0]))

    def test_diem_tron_thanh_moc_khong_lien_quan_thi_giu_nguyen(self):
        # Đang Thận trọng thì 37 không phải mốc đổi giai đoạn, ghi 37.0 như website
        self.assertIn("Nhiệt kế 37.0 điểm, Thận trọng;", chu(dung(nhiet_ke(diem=36.97, vung=2))[0]))

    def test_o_chien_luoc_theo_nhom(self):
        # File tín hiệu chỉ ghi nhóm: chữ lớn là giai đoạn đang áp dụng, số kiểm định của cả nhóm thì ghi tên ghép
        th = lambda gd, cl=(): dict(giai_doan=dict(giai_doan=gd), chien_luoc=list(cl))
        am = dict(ten="Chiến lược A", giai_doan_hop="thuan_loi", canh_bao=dict(bat_loi=dict(ky_vong=-1.0)))
        for vung, diem, ten in (1, 20.0, "Phòng thủ"), (2, 41.0, "Thận trọng"):
            html, _ = dung(nhiet_ke(diem=diem, vung=vung), th("bat_loi", [am]))
            o = chu("</style>" + html.split("Giai đoạn cho chiến lược</div>")[1].split("</section>")[0]).strip()
            self.assertEqual(o, f"{ten} Chưa có chiến lược nào của WeHa phù hợp giai đoạn này. Cả 1 chiến lược đều có lãi kỳ vọng âm khi Phòng thủ và Thận trọng, theo kiểm định lịch sử.")
        for vung, diem, ten in (4, 65.0, "Tích cực"), (5, 90.0, "Rất tích cực"):
            self.assertIn(f"Giai đoạn cho chiến lược {ten} Giai đoạn hợp với Chiến lược A.", chu(dung(nhiet_ke(diem=diem, vung=vung), th("thuan_loi", [am]))[0]))

    def test_o_chien_luoc_bo_khi_trai_nhom(self):
        html, _ = dung(nhiet_ke(diem=41.0, vung=2), dict(giai_doan=dict(giai_doan="trung_tinh"), chien_luoc=[]))
        self.assertNotIn("Giai đoạn cho chiến lược", html)
        self.assertIn('class="kpi k2"', html)

    def test_thieu_truong_thi_dung_ma_5(self):
        for bo in ("date", "score", "zone", "alloc", "backtest", "regime_horizons", "history", "stats", "zones"):
            raw = nhiet_ke()
            del raw[bo]
            self.dung_ma_5(raw, bo)

    def dung_ma_5(self, raw, ten):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            nk.doc_nhiet_ke(raw)
        self.assertEqual(e.exception.code, 5, ten)

    def test_so_hong_thi_dung_ma_5(self):
        self.dung_ma_5(nhiet_ke(moi=dict(zone=6)), "vùng lạ")
        self.dung_ma_5(nhiet_ke(chot="2026-12-18", vung_chot=3, moi=dict(zone=6)), "vùng lạ, file mới")
        thieu, trong = nhiet_ke(), nhiet_ke()
        thieu["zones"].pop()
        trong["regime_horizons"]["regimes"][2]["h"]["3m"]["hit"] = None
        self.dung_ma_5(thieu, "thiếu vùng")
        self.dung_ma_5(trong, "thống kê trống")


if __name__ == "__main__":
    unittest.main()
