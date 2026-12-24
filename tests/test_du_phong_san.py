"""% giá của mã bản đồ khi nguồn còn ghi sàn HNX sau ngày chuyển sàn 28/12/2026. Mọi số là số giả."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "thong-ke-giua-phien"))
import du_phong as dp  # noqa: E402

SAU = "2026-12-28"


def dong(ma, san):
    return dict(code=ma, floor=san, date=SAU, time="15:12:04", basicPrice=100, close=104, nmVolume=20)


class SanCuaMa(unittest.TestCase):
    def test_ma_con_ghi_hnx_van_co_gia(self):
        with patch.object(dp, "get", return_value={"data": [dong("AAA", "HOSE"), dong("HHH", "HNX")]}):
            self.assertEqual(dp.pct_values(["AAA", "HHH", "KHO"], SAU, True, []), {"AAA": 4, "HHH": 4, "KHO": None})

    def test_san_khac_van_bi_bo(self):
        with patch.object(dp, "get", return_value={"data": [dong("AAA", "UPCOM")]}):
            self.assertEqual(dp.pct_values(["AAA"], SAU, True, []), {"AAA": None})


if __name__ == "__main__":
    unittest.main()
