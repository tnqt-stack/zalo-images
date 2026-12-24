"""Bù số Vietcap khi 299 mã HNX chuyển sang HOSE ngày 28/12/2026. Mọi mã và số trong file này là số giả."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "thong-ke-giua-phien"))
import bu_du_lieu as bu  # noqa: E402

TRUOC, SAU = "2026-12-25", "2026-12-28"
HOSE = [f"A{i:03d}" for i in range(404)]
HNX_CU = [f"H{i:03d}" for i in range(299)]


def dong(ma, i, ngay, **tin):
    """Một dòng bảng giá: lần lượt tăng, giảm, đứng giá; khối ngoại mua ròng 1 tỷ mỗi mã."""
    gia = 10000 + (100, -100, 0)[i % 3] * (1 + i / 1000)
    return {"listingInfo": dict(dict(symbol=ma, stockType="STOCK", refPrice=10000, listedShare=1e6, tradingDate=ngay), **tin),
            "matchPrice": dict(matchPrice=gia, accumulatedVolume=500, foreignBuyValue=2e9, foreignSellValue=1e9)}


def hose(ngay):
    return [dong(s, i, ngay) for i, s in enumerate(HOSE)]


def hnx_cu(ngay, so_thieu=0, **thieu):
    """299 mã HNX cũ trong nhóm HOSE; `so_thieu` mã cuối bị nguồn điền thiếu."""
    return [dong(s, i, ngay, **(thieu if i >= 299 - so_thieu else {})) for i, s in enumerate(HNX_CU)]


def nguon(bang):
    theo_ma = {o["listingInfo"]["symbol"]: o for o in bang}

    def http(url, data=None, headers=None):
        if "getByGroup" in url:
            return [{"symbol": s} for s in theo_ma]
        if "getList" in url:
            return [theo_ma[s] for s in json.loads(data)["symbols"]]
        return {"data": [{"code": s, "icbLv2": {"name": f"Ngành {i % 7}"}} for i, s in enumerate(theo_ma)]}
    return patch.object(bu, "http_json", side_effect=http)


def chay(bang, day):
    ra = io.StringIO()
    with nguon(bang), contextlib.redirect_stdout(ra):
        return bu.vci_market(1000, 1001, day), ra.getvalue()


class BangGiaVietcap(unittest.TestCase):
    def test_truoc_ngay_chuyen_san_404_ma_la_du(self):
        v, chu = chay(hose(TRUOC), TRUOC)
        self.assertEqual(sum(v["breadth"].values()), 404)
        self.assertEqual(v["foreign"]["net"], 404e9)
        self.assertEqual(len(v["contrib"]["up"]), 5)
        self.assertEqual(chu, "")

    def test_tu_ngay_chuyen_san_du_703_ma(self):
        v, chu = chay(hose(SAU) + hnx_cu(SAU), SAU)
        self.assertEqual(sum(v["breadth"].values()), 703)
        self.assertEqual(v["foreign"]["net"], 703e9)
        self.assertEqual(len(v["contrib"]["up"]), 5)
        self.assertTrue(v["industries"] and v["lagging"])
        self.assertEqual(chu, "")

    def test_nguon_doi_san_tre_thi_khong_dung_so_404_ma(self):
        v, chu = chay(hose(SAU), SAU)
        self.assertEqual(v, {})
        self.assertIn("404", chu)

    def test_ma_con_mang_so_phien_cu_khong_duoc_tinh(self):
        self.assertEqual(chay(hose(TRUOC) + hnx_cu("2026-12-23"), TRUOC), chay(hose(TRUOC), TRUOC))
        self.assertEqual(chay(hose(SAU) + hnx_cu("2026-12-23"), SAU)[0], {})

    def test_dong_khong_ghi_ngay_van_tinh(self):
        v, _ = chay(hose(None) + hnx_cu(None), SAU)
        self.assertEqual(sum(v["breadth"].values()), 703)

    def test_nhieu_ma_thieu_so_co_phieu_thi_bo_keo_de(self):
        v, chu = chay(hose(SAU) + hnx_cu(SAU, 49, listedShare=None), SAU)
        self.assertFalse({"contrib", "industries", "lagging"} & set(v))
        self.assertIn("49 mã", chu)
        # Độ rộng và khối ngoại không cần số cổ phiếu nên phải cùng một tập mã
        self.assertEqual(sum(v["breadth"].values()), 703)
        self.assertEqual(v["foreign"]["net"], 703e9)

    def test_nhieu_ma_thieu_gia_tham_chieu_thi_bo_keo_de(self):
        v, chu = chay(hose(SAU) + hnx_cu(SAU, 49, refPrice=0), SAU)
        self.assertNotIn("contrib", v)
        self.assertIn("49 mã", chu)

    def test_vai_ma_thieu_so_co_phieu_van_co_keo_de(self):
        v, chu = chay(hose(SAU) + hnx_cu(SAU, 9, listedShare=None), SAU)
        self.assertEqual(len(v["contrib"]["up"]), 5)
        self.assertEqual(chu, "")


class MaThoat(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.goc = Path(tam.name)
        thu_muc = self.goc / "thong-ke-giua-phien"
        so = dict(index=dict(ref=1000, value=1001), liq={"curr": [0] * 30 + [5000], "put_through": 100},
                  pct={s: 0.5 for s in HOSE[:60]}, contrib={"up": [], "down": []}, foreign={"net": None},
                  deriv=dict(ref=1000, price=1001), morning_volume=2e8)
        for ngay in (TRUOC, SAU):
            (thu_muc / ngay).mkdir(parents=True)
            (thu_muc / ngay / "data.json").write_text(json.dumps(so), "utf8")
        (thu_muc / "universe.json").write_text(json.dumps({"groups": {"Nhóm giả": dict.fromkeys(HOSE[:60], 1)}}), "utf8")
        (thu_muc / "history.json").write_text('{"morning_volume": {}}', "utf8")
        self.file = thu_muc / SAU / "data.json"

    def main(self, bang):
        with nguon(bang), patch.object(bu, "ROOT", self.goc), contextlib.redirect_stdout(io.StringIO()), \
                patch("sys.argv", ["bu_du_lieu.py", SAU, "--phien", "giua"]):
            bu.main()

    def test_truot_nguong_thi_ma_4_va_giu_nguyen_file(self):
        truoc = self.file.read_bytes()
        for bang in (hose(SAU), hose(SAU) + hnx_cu(SAU, 49, listedShare=None)):
            with self.assertRaises(SystemExit) as thoat:
                self.main(bang)
            self.assertEqual(thoat.exception.code, 4)
            self.assertEqual(self.file.read_bytes(), truoc)

    def test_du_ma_thi_ghi_file(self):
        self.main(hose(SAU) + hnx_cu(SAU))
        self.assertEqual(json.loads(self.file.read_text("utf8"))["foreign"]["net"], 703e9)


if __name__ == "__main__":
    unittest.main()
