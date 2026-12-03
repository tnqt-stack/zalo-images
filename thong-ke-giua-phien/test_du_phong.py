"""Kiểm tra ranh giới phiên và dữ liệu thiếu bằng phản hồi API mô phỏng."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import du_phong as dp


DAY = dt.date(2026, 12, 3)
TODAY = DAY.isoformat()


def payload(symbol):
    minutes = [*range(555, 690), *range(780, 886)]
    times = [int(dt.datetime.combine(DAY, dt.time(n // 60, n % 60), dp.VN).timestamp()) for n in minutes]
    prices = [1000 + n / 100 for n in minutes]
    return dict(t=times, c=prices, h=[v + 1 for v in prices], l=[v - 1 for v in prices], s="ok")


def api(url, **params):
    if url == dp.CHART:
        return payload(params["symbol"])
    if url.endswith("/vnmarket_prices"):
        return {"data": [
            dict(code="VNINDEX", floor="HOSE", date=TODAY, time="15:12:04", close=1008.85,
                 change=8.85, high=1010, low=1003, nmValue=5e12, ptValue=1e12, accumulatedVal=6e12),
            dict(code="VNINDEX", floor="HOSE", date="2026-12-02", time="15:12:04",
                 close=1000, nmValue=4e12, accumulatedVal=7e12)]}
    if url.endswith("/stock_prices"):
        return {"data": [dict(code="VIC", floor="HOSE", date=TODAY, time="15:12:04",
                              basicPrice=100, close=104, nmVolume=20)]}
    if url.endswith("/stock_intraday_latest"):
        return {"data": [dict(code="VIC", tradingDate=TODAY, time=tm, accumulatedVol=vol, last=price)
                         for tm, vol, price in [("11:29:59", 10, 100), ("13:00:01", 20, 104)]]}
    raise AssertionError(url)


@patch.object(dp, "get", side_effect=api)
class SessionTests(unittest.TestCase):
    def test_morning_rebuilt_after_close(self, _):
        d, _ = dp.collect(DAY, "giua", True, dt.datetime(2026, 12, 3, 16, tzinfo=dp.VN))
        self.assertEqual(d["series"][-1], ["11:30", 1006.89])
        self.assertEqual(d["asof"], "11:29")
        self.assertEqual(d["pct"]["VIC"], 0)
        self.assertIsNone(d["pct"]["FPT"])
        self.assertIsNone(d["morning_volume"])
        self.assertEqual(d["liq"]["curr"], [None] * 31)
        self.assertEqual(d["index"]["low_time"], "09:15")

    def test_trial_close_keeps_morning_slot(self, _):
        now = dt.datetime(2026, 12, 3, 12, tzinfo=dp.VN)
        d, _ = dp.collect(DAY, "cuoi", True, now)
        self.assertTrue(d["provisional"])
        self.assertEqual(d["time"], "11:30")
        self.assertEqual(len(d["liq"]["curr"]), 55)
        self.assertIsNone(d["liq"]["curr"][54])
        with self.assertRaisesRegex(ValueError, "15:00"):
            dp.collect(DAY, "cuoi", False, now)

    def test_close_and_reference(self, _):
        d, _ = dp.collect(DAY, "cuoi", False, dt.datetime(2026, 12, 3, 15, 5, tzinfo=dp.VN))
        self.assertFalse(d["provisional"])
        self.assertEqual(d["series"][-1][0], "14:45")
        self.assertEqual(d["liq"]["curr"][-1], 5000)
        self.assertEqual(d["liq"]["total"]["prev"], 7000)
        self.assertEqual(d["pct"]["VIC"], 4)

    def test_stale_empty_or_unconfirmed(self, _):
        self.assertEqual(dp.candles("VNINDEX", DAY - dt.timedelta(days=1), "11:30"), {})
        bars = dp.candles("VNINDEX", DAY, "14:45")
        with self.assertRaisesRegex(ValueError, "sau 15:00"):
            dp.index_values(bars, {}, {"close": 1000}, True)
        del bars["14:45"]
        with self.assertRaisesRegex(ValueError, "14:45"):
            dp.index_values(bars, {}, {"close": 1000}, True)

    def test_existing_official_data_survives(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / TODAY / "data.json"
            target.parent.mkdir()
            target.write_bytes(b'{"source":"VCBS"}')
            with patch.object(dp, "ROOT", base), patch.object(dp, "collect", return_value=({"source": "VNDirect"}, [])), patch("sys.argv", ["du_phong.py", TODAY]):
                self.assertEqual(dp.main(), 4)
            self.assertEqual(target.read_bytes(), b'{"source":"VCBS"}')


if __name__ == "__main__":
    unittest.main()
