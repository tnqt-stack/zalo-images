"""Tín hiệu mã qua hai phiên HNX nghỉ giao dịch 24 và 25/12/2026. Mọi mã và số trong file này là số giả."""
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


def anh(phien, tin_hieu, vu_tru=None):
    """Dựng ảnh tới `phien`; trả {số Mạnh, mẫu số, số Mạnh phiên trước, mới lên, mất, html}."""
    k = NGAY.index(phien) + 1
    ls = dict(ngay=NGAY[:k], tin_hieu_ma=["Mạnh", "Trung bình", "Yếu"],
              tin_hieu_nganh=["Tham gia", "Nắm giữ", "Quan sát", "Rời bỏ"],
              ma={s: [None if t is None else [50, 0, t, 0, 0] for t in v[:k]] for s, v in tin_hieu.items()})
    vutru = [dict(ma=s, nganh_de_xuat="Ngành 1", th_ma="Yếu", diem=50.0) for s in (vu_tru or tin_hieu)]
    nganh = [dict(nganh=f"Ngành {i}", hang=i, hang_truoc=i, diem=60.0, de_xuat="Tham gia") for i in range(1, 23)]
    m = dict(phien=phien, diem=50.0, vung="Trung tính", zone=3, tuan=50.0, thang=50.0, quy=50.0, eq0=50, cp_lai_3m=50,
             nguong=[dict(ten=f"Vùng {i}", tu=i * 20) for i in range(5)],
             tt=dict(equity=50, bonds=30, gold=10, cash=10), v3=dict(vni_3m=1.0, since=2020, hit_3m=50))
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


if __name__ == "__main__":
    unittest.main()
