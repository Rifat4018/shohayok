"""Run: python -m unittest discover tests   (no internet or Applink key needed)"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

os.environ["SHOHAYOK_DATA"] = tempfile.mkdtemp(prefix="shohayok_test_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shohayok.core import agents, applink as al, backend as be, brain, kagoj, porashona, scheduler, server, ussd  # noqa: E402

SID = "8801911112222"


def no_weather(d):
    w = {"current": {"temperature_2m": 30}, "daily": {"time": ["2026-01-01"] * 3, "temperature_2m_max": [41, 33, 32],
         "temperature_2m_min": [28] * 3, "precipitation_sum": [95, 10, 0], "wind_speed_10m_max": [20] * 3}}
    return w, be.assess_risk(w, {"daily": {"river_discharge": [100, 250]}})


be.district_risk = no_weather


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        be.init_db()
        cls.cfg = be.load_config()
        cls.p = al.MockProvider(cls.cfg)


class TestNumbers(Base):
    def test_normalize(self):
        self.assertEqual(be.normalize_msisdn("01912-345678"), "8801912345678")
        self.assertEqual(be.normalize_msisdn("+8801412345678"), "8801412345678")
        with self.assertRaises(ValueError):
            be.normalize_msisdn("01712345678")       # not Banglalink

    def test_tel(self):
        self.assertEqual(be.from_tel("tel: +8801959979376 "), "8801959979376")
        self.assertEqual(be.to_tel("8801959979376"), "tel:8801959979376")


class TestBrain(Base):
    def ask(self, text):
        return brain.handle(SID, text, self.p, send=False)

    def test_gov_guides_never_ai(self):
        for text, sid in [("NID thik korte ki lage?", "nid"), ("jomi namjari koto taka", "namjari"),
                          ("jonmo nibondhon", "birth"), ("boyosko bhata", "oldage"), ("passport korbo", "passport")]:
            r = self.ask(text)
            self.assertEqual(r["intent"], "gov_guide", text)
            self.assertEqual(r["entities"]["service"], sid)
            self.assertEqual(r["source"], "content")

    def test_namjari_fee_exact(self):
        self.assertIn("1,170", self.ask("namjari")["reply"])

    def test_quiz_cycle(self):
        r = self.ask("QUIZ")
        self.assertEqual(r["intent"], "quiz")
        q = porashona.question(r["entities"]["qid"])
        r2 = self.ask("ABCD"[q["answer"]])
        self.assertEqual(r2["intent"], "quiz_answer")
        self.assertTrue(r2["reply"].startswith("Correct"))

    def test_offline_study(self):
        r = self.ask("newton er 2nd law ki?")
        self.assertEqual(r["source"], "offline-kb")
        self.assertIn("F = ma", r["reply"])

    def test_network_report(self):
        r = self.ask("net nai Chilmari bazar")
        self.assertEqual(r["intent"], "network")

    def test_subscribe_stop(self):
        self.assertEqual(self.ask("REG kurigram")["intent"], "subscribe")
        self.assertEqual(be.get_subscriber(SID)["status"], "active")
        self.assertEqual(self.ask("STOP")["intent"], "unsubscribe")
        self.assertEqual(be.get_subscriber(SID)["status"], "unsubscribed")

    def test_mock_test_purchase(self):
        r = self.ask("MOCK")
        code = r["reply"].split("demo OTP ")[1].rstrip(")")
        before = porashona.ensure(SID)["mock_credits"]
        self.assertIn("received", self.ask(f"OTP {code}")["reply"])
        self.assertEqual(porashona.ensure(SID)["mock_credits"], before + 1)

    def test_agent_referral(self):
        code = agents.register("8801411110000", "Test Store", "Bhola")
        r = brain.handle("8801422220000", f"JOIN {code}", self.p, send=False)
        self.assertEqual(r["intent"], "join_agent")
        self.assertEqual(agents.stats()["referrals"] >= 1, True)

    def test_sms_segments(self):
        self.assertEqual(brain.segments("a" * 160), 1)
        self.assertEqual(brain.segments("a" * 161), 2)
        self.assertEqual(brain.segments("অ" * 70), 1)


class TestUssd(Base):
    def run_flow(self, sid, steps):
        out = None
        for i, m in enumerate(steps):
            out = ussd.handle(sid, SID, m, "mo-init" if i == 0 else "mo-cont", self.p, send=False)
        return out

    def test_menu_ascii(self):
        text, final = self.run_flow("S1", ["*213#"])
        self.assertFalse(final)
        self.assertTrue(all(32 <= ord(c) < 127 or c == "\n" for c in text))

    def test_quiz_round_ascii(self):
        text, _ = self.run_flow("S2", ["*213#", "1", "1"])
        self.assertTrue(all(32 <= ord(c) < 127 or c == "\n" for c in text), text)

    def test_kagoj_and_track(self):
        text, final = self.run_flow("S3", ["*213#", "2", "3", "1"])
        self.assertTrue(final)
        self.assertTrue(any(t["service"] == "namjari" for t in kagoj.trackers()))

    def test_network(self):
        text, final = self.run_flow("S4", ["*213#", "4", "1", "1", "Mirpur 10"])
        self.assertTrue(final)
        self.assertIn("Report #", text)

    def test_weather(self):
        text, final = self.run_flow("S5", ["*213#", "3", "1"])
        self.assertIn("DANGER", text)


class TestJobsAndServer(Base):
    def test_jobs(self):
        porashona.register(SID, "T", "SSC", "01422334455")
        be.upsert_subscriber(SID, "Dhaka", "active", "sms")
        for name in ("daily_quiz", "parent_reports", "kagoj_reminders", "weekly_rewards", "billing_sync"):
            self.assertNotIn("error", scheduler.run(name, self.p, self.cfg), name)

    def test_revenue_model(self):
        rows = be.project_revenue(self.cfg)
        self.assertEqual(len(rows), 6)
        self.assertAlmostEqual(rows[0]["banglalink"] + rows[0]["developer"], rows[0]["gross"])

    def test_callback_server(self):
        srv = server.CallbackServer(lambda: al.MockProvider(be.load_config()))
        srv.start("127.0.0.1", 8799)
        try:
            req = urllib.request.Request("http://127.0.0.1:8799/sms/receive", method="POST",
                                         data=json.dumps({"sourceAddress": "tel:8801933334444", "message": "QUIZ"}).encode(),
                                         headers={"Content-Type": "application/json"})
            self.assertEqual(json.loads(urllib.request.urlopen(req).read())["statusCode"], "S1000")
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
