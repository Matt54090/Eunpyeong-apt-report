"""오프라인 테스트: python -m unittest discover -s tests"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from report import daily, fetch, judge


def raw(name="A단지", seq="11380-1", area="84.97", price="90,000", ymd=(2026, 11, 20),
        floor="10", cancel="", dong="불광동"):
    y, m, d = ymd
    return {"aptNm": name, "aptSeq": seq, "excluUseAr": area, "dealAmount": price,
            "dealYear": str(y), "dealMonth": str(m), "dealDay": str(d), "floor": floor,
            "cdealType": cancel, "umdNm": dong, "jibun": "1", "dealingGbn": "중개거래"}


def norm(kind="apt", **kw):
    return judge.normalize(kind, raw(**kw))


class JudgeTest(unittest.TestCase):
    def test_new_high_and_delta(self):
        old = norm(price="80,000", ymd=(2025, 1, 5))
        new = norm(price="90,000")
        r = judge.judge([new], [old, new])[0]
        self.assertEqual((r["prev_max"], r["delta"]), (80000, 10000))

    def test_same_price(self):
        old = norm(price="90,000", ymd=(2025, 1, 5))
        new = norm(price="90,000")
        self.assertEqual(judge.judge([new], [old, new])[0]["delta"], 0)

    def test_first_trade_has_no_baseline(self):
        new = norm()
        self.assertIsNone(judge.judge([new], [new])[0]["delta"])

    def test_cancelled_prior_ignored_and_new_cancelled_skipped(self):
        bad = norm(price="99,000", ymd=(2025, 1, 5), cancel="O")
        old = norm(price="80,000", ymd=(2025, 2, 5))
        new = norm(price="90,000")
        r = judge.judge([new], [bad, old, new])[0]
        self.assertEqual(r["delta"], 10000)
        self.assertEqual(judge.judge([norm(cancel="O")], [old]), [])

    def test_area_and_kind_are_separate_products(self):
        small = norm(area="59.9", price="95,000", ymd=(2025, 1, 5))
        presale = norm("presale", price="95,000", ymd=(2025, 1, 5))
        new = norm(price="90,000")
        self.assertIsNone(judge.judge([new], [small, presale, new])[0]["delta"])

    def test_later_dated_higher_trade_not_counted_as_prior(self):
        later = norm(price="99,000", ymd=(2026, 11, 25))
        older = norm(price="80,000", ymd=(2025, 1, 5))
        new = norm(price="90,000", ymd=(2026, 11, 20))
        self.assertEqual(judge.judge([new], [older, new, later])[0]["delta"], 10000)


class DiffTest(unittest.TestCase):
    def test_duplicates_counted(self):
        a = raw()
        newly, _ = judge.diff_month([a], [a, dict(a)])
        self.assertEqual(len(newly), 1)

    def test_first_fetch_is_baseline(self):
        self.assertEqual(judge.diff_month(None, [raw()]), ([], []))

    def test_registration_fields_do_not_make_row_new(self):
        a = raw()
        b = {**a, "aptDong": "101", "rgstDate": "26.12.01"}
        self.assertEqual(judge.diff_month([a], [b]), ([], []))

    def test_turned_cancelled(self):
        a = raw()
        newly, turned = judge.diff_month([a], [{**a, "cdealType": "O"}])
        self.assertEqual((len(newly), len(turned)), (0, 1))


class ParseTest(unittest.TestCase):
    def test_ok_response(self):
        xml = ("<response><header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>"
               "<body><items><item><aptNm>A</aptNm><dealAmount> 90,000</dealAmount></item></items>"
               "<totalCount>1</totalCount></body></response>")
        code, _, total, items = fetch.parse_xml(xml)
        self.assertEqual((code, total, items[0]["dealAmount"]), ("000", 1, "90,000"))

    def test_gateway_error(self):
        xml = ("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR"
               "</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        self.assertEqual(fetch.parse_xml(xml)[0], "30")


class DailyFlowTest(unittest.TestCase):
    def test_end_to_end(self):
        now = datetime(2026, 12, 3, 7, 40, tzinfo=daily.KST)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with mock.patch.object(daily, "RAW_DIR", root / "수집"), \
                 mock.patch.object(daily, "OUT_DIR", root / "산출"):
                # 이력: 2025-01 에 8억
                daily.write_rows(daily.raw_path("apt", "202501"), [raw(price="80,000", ymd=(2025, 1, 5))])
                daily.write_rows(daily.raw_path("presale", "202501"), [])
                stored = [raw(price="85,000", ymd=(2026, 11, 2))]
                daily.write_rows(daily.raw_path("apt", "202611"), stored)
                today = {("apt", "202611"): stored + [raw(price="90,000"), raw(name="B단지", seq="2", area="59.8", price="70,000", dong="응암동")]}
                rc = daily.mode_daily("unused", now, fetcher=lambda k, ym: today.get((k, ym), []))
                self.assertEqual(rc, 0)
                html = (root / "산출" / "index.html").read_text(encoding="utf-8")
                self.assertIn("새로 공개 2건 · 신고가 1건", html)
                self.assertTrue((root / "산출" / "archive" / "20261203.html").exists())


if __name__ == "__main__":
    unittest.main()
