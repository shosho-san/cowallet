import unittest

from app.settlement_math import cents, snapshot


def buy(i, payer, gross, share=50, month="2026-11"):
    return dict(id=i, key=str(i), date=month+"-03", period=month, payer=payer, gross=cents(gross), percent=share)


def pay(i, debtor, amount, month="2026-11"):
    return dict(id=i, date=month+"-25", period=month, debtor=debtor, cents=cents(amount), voided=False)


def book(purchases, payments=(), refunds=(), month="2026-12"):
    return snapshot(purchases, refunds, payments, month, 19)


class SettlementMathTests(unittest.TestCase):
    def test_reference_and_reverse(self):
        for a, b, expected in [(400, 100, 15000), (100, 400, -15000), (100, 100, 0)]:
            result = book([buy(1, 19, a), buy(2, 34, b)])
            self.assertEqual(result["balance"], expected)
            self.assertEqual(sum(result["shares"]), sum(result["advances"]))

    def test_monthly_and_custom_shares(self):
        purchases = [buy(1, 19, 400, 60), buy(2, 34, 100, 60)]
        self.assertEqual(book(purchases)["balance"], 10000)
        purchases[0]["percent"] = 100
        self.assertEqual(book(purchases)["balance"], -6000)
        purchases[1]["percent"] = 0
        self.assertEqual(book(purchases)["balance"], 0)

    def test_odd_cent(self):
        self.assertEqual(book([buy(1, 19, "3.01")])["shares"], [151, 150])
        for amount in range(1, 101):
            for percent in range(101):
                p = dict(buy(1, 19, 1, percent), gross=amount)
                self.assertEqual(sum(book([p])["shares"]), amount)

    def test_fifo_compensation_then_partial_and_final_cash(self):
        buys = [buy(1, 19, 400), buy(2, 34, 100)]
        partial = pay(1, 34, 100)
        result = book(buys, [partial])
        a, b = result["purchases"]
        self.assertEqual((a["offset"], a["paid"], a["remaining"], a["state"]), (5000, 10000, 5000, "partial"))
        self.assertEqual((b["remaining"], b["state"], result["balance"]), (0, "settled", 5000))
        result = book(buys, [partial, pay(2, 34, 50, "2026-12")])
        self.assertEqual(result["balance"], 0)
        self.assertEqual(result["allocations"][2], [{"purchase": "1", "cents": 5000}])
        self.assertEqual(result["purchases"][0]["state"], "settled")

    def test_merchant_refund_in_next_month_uses_net_rounding(self):
        purchases = [buy(1, 19, "10.03")]
        refund = dict(purchase="1", cents=1, period="2026-12")
        nov = book(purchases, refunds=[refund], month="2026-11")
        dec = book(purchases, refunds=[refund])
        self.assertEqual(nov["shares"], [502, 501])
        self.assertEqual(dec["shares"], [501, 501])

    def test_carry_and_correction_after_payment(self):
        payments = [pay(4, 34, 100, "2026-12")]
        purchases = [buy(1, 19, 200)]
        self.assertEqual(book(purchases, payments, month="2026-11")["balance"], 10000)
        self.assertEqual(book(purchases, payments)["balance"], 0)
        purchases[0]["gross"] = 8000
        self.assertEqual(book(purchases, payments)["balance"], -6000)
        self.assertEqual(book([], payments)["balance"], -10000)
        self.assertEqual(book([], payments)["allocations"], {})

    def test_new_opposite_purchase_does_not_displace_a_completed_payment(self):
        buys = [buy(1, 19, 400), buy(2, 34, 400, month="2026-12")]
        result = book(buys, [pay(9, 34, 200)])
        self.assertEqual(result["balance"], -20000)
        self.assertEqual(result["allocations"][9], [{"purchase": "1", "cents": 20000}])
        self.assertEqual([p["state"] for p in result["purchases"]], ["settled", "due"])
