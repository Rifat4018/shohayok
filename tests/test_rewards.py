"""Prize Challenge: fairness, coins, prize pool limits, payouts."""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

os.environ.setdefault("SHOHAYOK_DATA", tempfile.mkdtemp(prefix="shohayok_test_"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shohayok.core import applink as al, backend as be, brain, porashona, rewards, ussd  # noqa: E402


class TestRewards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        be.init_db()
        cls.cfg = be.load_config()
        cls.p = al.MockProvider(cls.cfg)

    def play(self, sid, right=True):
        brain.handle(sid, "PLAY", self.p, cfg=self.cfg, send=False)
        for qid in rewards.todays_questions():
            q = porashona.question(qid)
            ans = "ABCD"[q["answer"] if right else (q["answer"] + 1) % 4]
            r = brain.handle(sid, ans, self.p, cfg=self.cfg, send=False)
        return r

    def test_same_questions_for_everyone(self):
        self.assertEqual(rewards.todays_questions(), rewards.todays_questions())
        self.assertNotEqual(rewards.todays_questions(date(2026, 1, 1)), rewards.todays_questions(date(2026, 1, 2)))

    def test_full_round_by_sms(self):
        sid = "8801911000501"
        r = self.play(sid, right=True)
        self.assertEqual(r["intent"], "challenge_answer")
        self.assertIn("Done: 5/5", r["reply"])
        self.assertGreaterEqual(rewards.balance(sid), 100)
        again = brain.handle(sid, "PLAY", self.p, cfg=self.cfg, send=False)["reply"]
        self.assertIn("done", again.lower())                 # one challenge per day

    def test_ussd_round(self):
        sid = "8801911000502"
        text, fin = ussd.handle("s1", sid, "", "mo-init", self.p, send=False, cfg=self.cfg)
        text, fin = ussd.handle("s1", sid, "6", "mo-cont", self.p, send=False, cfg=self.cfg)
        self.assertIn("Q1/5", text)
        self.assertTrue(all(ord(ch) < 128 for ch in text))
        for qid in rewards.todays_questions():
            text, fin = ussd.handle("s1", sid, str(porashona.question(qid)["answer"] + 1), "mo-cont", self.p,
                                    send=False, cfg=self.cfg)
        self.assertTrue(fin)
        self.assertIn("5/5", text)

    def test_redeem(self):
        sid = "8801911000503"
        rewards.add_coins(sid, 400, "test")
        self.assertIn("free mock test", rewards.redeem(sid, "mock", self.cfg))
        self.assertEqual(rewards.balance(sid), 100)
        self.assertIn("needs", rewards.redeem(sid, "mock", self.cfg))

    def test_pool_never_exceeds_earnings(self):
        for gross in (0, 100, 999, 50000):
            with be.db() as conn:
                conn.execute("DELETE FROM revenue_events")
                conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status) VALUES (?,?,?,?,?)",
                             (be.now_str(), "subscription", "x", gross, "success"))
            pool = rewards.prize_pool(c=self.cfg)
            self.assertLessEqual(sum(pool["prizes"]), pool["pool"] + 1e-9)
            self.assertTrue(all(p == 0 or p >= 10 for p in pool["prizes"]))

    def test_close_week_idempotent_and_eligibility(self):
        ws = rewards.week_start(date.today() - timedelta(days=7))
        sid_ok, sid_short = "8801911000601", "8801911000602"
        be.subscribe_direct(sid_ok, "Sylhet", "sms", self.p)
        be.subscribe_direct(sid_short, "Rangpur", "sms", self.p)
        with be.db() as conn:
            conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status) VALUES (?,?,?,?,?)",
                         ((ws + timedelta(days=1)).isoformat() + " 10:00:00", "subscription", "x", 20000, "success"))
            for d in range(5):
                conn.execute("INSERT INTO challenges VALUES (?,?,?,?,?,?,?,?)",
                             (sid_ok, (ws + timedelta(days=d)).isoformat(), "[]", 5, 5, 100, "x", "x"))
            conn.execute("INSERT INTO challenges VALUES (?,?,?,?,?,?,?,?)",
                         (sid_short, ws.isoformat(), "[]", 5, 5, 999, "x", "x"))
        msg = rewards.close_week(self.p, ws, self.cfg)
        self.assertIn("prize", msg)
        winners = [x["sub_id"] for x in rewards.payouts() if x["week"] == ws.isoformat()]
        self.assertIn(sid_ok, winners)
        self.assertNotIn(sid_short, winners)                 # played only 1 day
        self.assertIn("already closed", rewards.close_week(self.p, ws, self.cfg))
        pid = rewards.payouts("pending")[0]["id"]
        with self.assertRaises(ValueError):
            rewards.mark_paid(pid, "")
        rewards.mark_paid(pid, "RCG123")
        self.assertEqual([x for x in rewards.payouts() if x["id"] == pid][0]["status"], "paid")


try:
    import tkinter  # noqa: F401
    HAS_TK = True
except ImportError:
    HAS_TK = False


@unittest.skipUnless(HAS_TK, "tkinter not installed")
class TestLogin(unittest.TestCase):
    def test_pin_hash(self):
        from shohayok.ui import launcher
        cfg = be.load_config()
        launcher.set_pin(cfg, "4321")
        self.assertTrue(launcher.check_pin(cfg, "4321"))
        self.assertFalse(launcher.check_pin(cfg, "1234"))
        self.assertNotIn("4321", open(be.CONFIG_PATH, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
