"""Parser and billing-cycle tests. Synthetic emails only, modelled on the card's alert format.

    .venv/bin/python -m unittest discover tests
"""
import sys
import unittest
from datetime import date
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import card  # noqa: E402


def alert(body, subject="A charge was authorized for your card", html=None):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["Date"] = "Sun, 06 Dec 2026 10:15:00 -0800"
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


def charged(merchant, amount="11.13"):
    return alert(f"View this transaction online. *** Your card was charged ${amount} at {merchant}. ***")


class ParseTest(unittest.TestCase):
    def merchant(self, raw):
        return card.parse("m1", raw)["merchant"]

    def test_purchase_fields(self):
        r = card.parse("m1", charged("GOOD EARTH NATURAL FOODS", "14.94"))
        self.assertEqual((r["kind"], r["amount"], r["date"]), ("purchase", 14.94, "2026-12-06"))
        self.assertEqual(r["merchant"], "Good Earth Natural Foods")

    def test_web_address_keeps_its_dots(self):           # was "Www"
        self.assertEqual(self.merchant(charged("WWW.CVS.COM")), "CVS.com")

    def test_entity_in_plain_text(self):                  # was "ANDRONICO&apos;S"
        self.assertEqual(self.merchant(charged("ANDRONICO&apos;S 1234")), "Andronico's")

    def test_shopify_prefix_without_star(self):           # was "Sp Pocket"
        self.assertEqual(self.merchant(charged("SP POCKET")), "Pocket")
        self.assertEqual(self.merchant(charged("SP * POCKET")), "Pocket")

    def test_html_only_email(self):
        msg = EmailMessage()
        msg["Subject"], msg["Date"] = "A charge was authorized", "Mon, 07 Dec 2026 09:00:00 -0800"
        msg.set_content("<p>Your card was charged <b>$15.00</b> at CANVA.</p>", subtype="html")
        self.assertEqual(card.parse("m2", msg.as_bytes())["merchant"], "Canva")

    def test_merchant_credit(self):
        r = card.parse("m3", alert("A merchant credit of $20.00 posted. Merchant: TRADER JOE&apos;S 0042 Amount: $20.00",
                                   subject="Merchant credit posted"))
        self.assertEqual((r["kind"], r["amount"], r["merchant"]), ("credit", 20.0, "Trader Joe's"))

    def test_statement(self):
        r = card.parse("m4", alert("Your statement balance is $1,234.56.", subject="Your statement is ready"))
        self.assertEqual((r["kind"], r["amount"]), ("statement", 1234.56))

    def test_unrelated_email_is_ignored(self):
        self.assertIsNone(card.parse("m5", alert("Your password was changed.", subject="Security notice")))


class MerchantTest(unittest.TestCase):
    def test_cleaning(self):
        for raw, want in [("SQ *BLUE BOTTLE", "Blue Bottle"), ("TST* LONGWAY 12345", "Longway"),
                          ("IN-N-OUT #123 CA", "In-N-Out"), ("BP 8000123", "BP"), ("SP PIMORONI LTD", "Pimoroni Ltd"),
                          ("Amazon.com", "Amazon.com"), ("FAIRFAX LUMBER AND HAR", "Fairfax Lumber And Har")]:
            self.assertEqual(card.clean_merchant(raw), want, raw)


class CycleTest(unittest.TestCase):
    def test_bounds(self):
        cases = [  # (today, closing day) -> (first day, last day)
            (date(2026, 12, 8), 24, date(2026, 11, 25), date(2026, 12, 24)),
            (date(2026, 12, 24), 24, date(2026, 11, 25), date(2026, 12, 24)),
            (date(2026, 12, 25), 24, date(2026, 12, 25), date(2027, 1, 24)),
            (date(2027, 1, 3), 24, date(2026, 12, 25), date(2027, 1, 24)),
            (date(2027, 2, 15), 31, date(2027, 2, 1), date(2027, 2, 28)),   # short month
            (date(2027, 3, 1), 31, date(2027, 3, 1), date(2027, 3, 31)),
        ]
        for today, close, a, b in cases:
            self.assertEqual(card.cycle_bounds(today, close), (a, b), today)

    def test_spend_nets_credits(self):
        recs = [{"kind": "purchase", "amount": 50.0, "date": "2026-12-01"},
                {"kind": "credit", "amount": 20.0, "date": "2026-12-02"},
                {"kind": "statement", "amount": 999.0, "date": "2026-12-02"},
                {"kind": "purchase", "amount": 7.0, "date": "2026-12-30"}]
        self.assertEqual(card.spend(recs, date(2026, 11, 25), date(2026, 12, 24)), 30.0)


if __name__ == "__main__":
    unittest.main()
