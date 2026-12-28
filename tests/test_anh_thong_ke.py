"""Nhãn độ rộng và ghi chú chuyển sàn trên ảnh Thống kê giữa phiên, cuối phiên. Mọi số trong file này là số giả."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC / "thong-ke-giua-phien"))
import ghi_chu_hnx as gc  # noqa: E402


def nap(thu_muc):
    spec = importlib.util.spec_from_file_location(thu_muc.replace("-", "_"), GOC / thu_muc / "build.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GIUA, CUOI = nap("thong-ke-giua-phien"), nap("thong-ke-cuoi-phien")
GIO = [f"{p // 60:02d}:{p % 60:02d}" for p in [*range(555, 691, 5), *range(780, 871, 5), 885]]


def so_gia(cuoi, uni, **them):
    moc, tk = (GIO, 55) if cuoi else (GIO[:28], 31)
    luy_ke = [i * 100 for i in range(tk)]
    d = dict(date="x", time="15:00" if cuoi else "11:30", asof="15:10", source="VCBS",
             index=dict(value=1000 + len(moc) - 1, ref=1000, high=1050, low=999, low_time="09:15"),
             series=[[t, 1000 + i] for i, t in enumerate(moc)],
             liq=dict({k: luy_ke for k in ("curr", "prev", "week1", "week2", "month")}, put_through=100,
                      total=dict.fromkeys(("curr", "prev", "week1", "week2", "month"), 9000)),
             contrib=dict(up=[["VCB", 1], ["BID", .9], ["CTG", .8], ["TCB", .7]], down=[["VIC", -1], ["VHM", -.9], ["GAS", -.8], ["HPG", -.7]]),
             industries=[["ngân hàng", 1], ["thép", .5]], foreign=dict(net=1e9, buy=[["FPT", 1]], sell=[["HPG", -1]]),
             deriv=dict(name="VN30F", price=1001, ref=1000, vn30=1000), pct={s: 0.5 for g in uni.values() for s in g},
             morning_volume=2e8)
    if cuoi:
        d["breadth"] = dict(up=11, flat=22, down=33)
    return dict(d, **them)


class AnhThongKe(unittest.TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        self.tam = Path(tam.name)

    def html(self, m, ngay, bat=False, **them):
        """HTML của mẫu `m` cho ngày `ngay`, dựng trong thư mục tạm."""
        goc = self.tam / f"{m.__name__}-{ngay}-{bat}"
        (goc / ngay).mkdir(parents=True, exist_ok=True)
        for f in ("style.css", "universe.json"):
            shutil.copy(m.ROOT / f, goc)
        (goc / "history.json").write_text('{"morning_volume": {"2026-01-01": 2e8}}', "utf8")
        uni = json.loads((goc / "universe.json").read_text("utf8"))["groups"]
        (goc / ngay / "data.json").write_text(json.dumps(so_gia(m is CUOI, uni, **them)), "utf8")
        with patch.object(m, "ROOT", goc), patch.object(gc, "GHI_CHU_HNX", bat), contextlib.redirect_stdout(io.StringIO()):
            return m.render(ngay).read_text("utf8")

    def test_do_rong_vcbs_ghi_ro_gom_etf_chung_quyen(self):
        so = " 11 tăng · 22 đứng · 33 giảm</p>"
        self.assertIn("<b>Toàn sàn HOSE (gồm cả ETF, chứng quyền):</b>" + so, self.html(CUOI, "2026-12-24"))
        khac = self.html(CUOI, "2026-12-22", source="VNDirect, Vietcap, DNSE")
        self.assertIn("<b>Toàn sàn HOSE:</b>" + so, khac)
        self.assertNotIn("chứng quyền", khac)

    def test_danh_sach_60_ma_giong_nhau_va_du_60(self):
        ds = [json.loads((m.ROOT / "universe.json").read_text("utf8"))["groups"] for m in (GIUA, CUOI)]
        self.assertEqual(ds[0], ds[1])
        self.assertEqual(len({s for g in ds[0].values() for s in g}), 60)

    def test_kl_phien_sang_chi_ghi_hom_qua_khi_dung_phien_lien_truoc(self):
        for truoc, day, nhan in (("2026-12-24", "2026-12-25", "Hôm qua"), ("2026-12-25", "2026-12-28", "Hôm qua"),
                                 ("2026-12-24", "2026-12-28", "24/12"), ("2026-12-31", "2027-01-04", "31/12")):
            self.assertEqual(GIUA.nhan_phien_truoc(truoc, day), nhan)
        self.assertIn("01/01", self.html(GIUA, "2026-12-28"))

    def test_tat_ghi_chu_thi_khong_co_dong_nao(self):
        for m in (GIUA, CUOI):
            self.assertNotIn("299 mã", self.html(m, "2026-12-28"))

    def test_bat_ghi_chu_chi_them_dung_mot_dong_trong_khoang_ngay(self):
        for m in (GIUA, CUOI):
            for ngay in ("2026-12-28", "2027-01-25"):
                bat = self.html(m, ngay, True)
                self.assertEqual(bat.count(gc.CAU), 1)
                self.assertEqual(bat.replace(f'<p class="sub">{gc.CAU}</p>', ""), self.html(m, ngay))
            for ngay in ("2026-12-25", "2027-01-26"):
                self.assertEqual(self.html(m, ngay, True), self.html(m, ngay))

    def test_ngay_cuoi_la_phien_cuoi_con_so_voi_phien_truoc_chuyen_san(self):
        phien = [d for i in range(60) if (d := dt.date(2026, 11, 30) + dt.timedelta(days=i)).weekday() < 5
                 and d != dt.date(2027, 1, 1)]
        con_cu = [d.isoformat() for i, d in enumerate(phien)
                  if d.isoformat() >= gc.TU_NGAY and phien[max(0, i - 20):i][0].isoformat() < gc.TU_NGAY]
        self.assertEqual((con_cu[0], con_cu[-1], len(con_cu)), (gc.TU_NGAY, gc.DEN_NGAY, 20))


if __name__ == "__main__":
    unittest.main()
