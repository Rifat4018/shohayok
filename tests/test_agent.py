"""Agent tests. The LLM is replaced by a local fake server that speaks the real Gemini / OpenAI (Groq) wire
formats, so the full tool-calling loop is tested without internet or keys."""
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("SHOHAYOK_DATA", tempfile.mkdtemp(prefix="shohayok_test_"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shohayok.core import agent, applink as al, backend as be, brain, career, llm, personal  # noqa: E402

SID = "8801913334444"
CALLS = []


def fake_weather(d):
    w = {"daily": {"time": ["2026-01-01"] * 3, "temperature_2m_max": [30] * 3, "temperature_2m_min": [20] * 3,
                   "precipitation_sum": [95, 10, 0], "wind_speed_10m_max": [20] * 3}}
    return w, be.assess_risk(w, None)


class FakeLLM(BaseHTTPRequestHandler):
    """Round 1: ask for get_weather + gov_service_guide. Round 2: final answer (without the fee, to test the guard)."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        CALLS.append((self.path, body))
        if self.path.startswith("/gem/"):
            has_result = any("functionResponse" in p for c in body["contents"] for p in c["parts"])
            assert body["tools"][0]["functionDeclarations"][0]["parameters"]["type"] == "OBJECT"
            if not has_result:
                parts = [{"functionCall": {"name": "get_weather", "args": {"district": "Sylhet"}}},
                         {"functionCall": {"name": "gov_service_guide", "args": {"query": "namjari"}}}]
            else:
                parts = [{"text": "**Sylhet** e bhari brishti. Namjari online e korun."}]
            out = {"candidates": [{"content": {"role": "model", "parts": parts}}], "usageMetadata": {"totalTokenCount": 99}}
        else:
            if self.path.endswith("/fail/chat/completions"):
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b'{"error":"rate limit"}')
                return
            has_result = any(m["role"] == "tool" for m in body["messages"])
            if not has_result:
                msg = {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "set_reminder",
                                                                  "arguments": json.dumps({"text": "Physics",
                                                                                           "when": "2030-01-01 19:00"})}}]}
            else:
                msg = {"role": "assistant", "content": "Reminder set: 1 Jan 7pm."}
            out = {"choices": [{"message": msg}], "usage": {"total_tokens": 50}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)


class TestAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        be.district_risk = fake_weather
        be.init_db()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeLLM)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        port = cls.srv.server_address[1]
        llm.GEMINI_BASE = f"http://127.0.0.1:{port}/gem"
        cls.base = f"http://127.0.0.1:{port}"
        cls.p = al.MockProvider(be.load_config())
        career.seed_samples()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def cfg(self, chain):
        c = be.load_config()
        c["ai"]["chain"] = chain
        return c

    def test_local_multi_intent(self):
        out = agent.run(SID, "HSC exam 20 din por, physics e durbol. Sylhet e brishti hobe? routine dao", self.p,
                        self.cfg([]))
        tools = [s["tool"] for s in out["steps"]]
        self.assertEqual(out["engine"], "local")
        self.assertIn("get_weather", tools)
        self.assertIn("make_study_plan", tools)
        self.assertIn("Physics", out["reply"])
        self.assertIn("live", out["provenance"])

    def test_asks_when_missing(self):
        out = agent.run(SID, "routine baniye dao", self.p, self.cfg([]))
        self.assertIn("When is your exam", out["reply"])

    def test_gemini_tool_loop_and_gov_guard(self):
        cfg = self.cfg([{"provider": "gemini", "api_key": "k", "model": "gemini-test", "enabled": True}])
        out = agent.run(SID, "Sylhet e brishti? namjari korbo", self.p, cfg)
        self.assertEqual(out["engine"], "llm")
        self.assertEqual([s["tool"] for s in out["steps"]], ["get_weather", "gov_service_guide"])
        self.assertIn("Tk", out["reply"])                 # verified fee appended by the guard
        self.assertNotIn("**", out["reply"])              # markdown stripped for SMS
        self.assertIn("verified", out["provenance"])
        self.assertIn("ai", out["provenance"])

    def test_fallback_chain_to_groq_style(self):
        cfg = self.cfg([{"provider": "openai", "api_key": "k", "model": "m", "base_url": self.base + "/fail",
                         "enabled": True},
                        {"provider": "openai", "api_key": "k", "model": "m2", "base_url": self.base + "/ok",
                         "enabled": True}])
        out = agent.run(SID, "remind me physics", self.p, cfg)
        self.assertEqual(out["engine"], "llm")
        self.assertTrue(out["errors"] and "429" in out["errors"][0])
        self.assertEqual(out["model"], "openai:m2")
        self.assertTrue(any(r["text"] == "Physics" for r in personal.reminders(SID)))

    def test_all_llms_down_uses_local(self):
        cfg = self.cfg([{"provider": "openai", "api_key": "k", "model": "m", "base_url": self.base + "/fail",
                         "enabled": True}])
        out = agent.run(SID, "newton er 2nd law ki", self.p, cfg)
        self.assertEqual(out["engine"], "local")
        self.assertIn("F = ma", out["reply"])

    def test_brain_routes_to_agent(self):
        r = brain.handle(SID, "HSC exam 20 din por routine baniye dao", self.p, cfg=self.cfg([]), send=False)
        self.assertEqual(r["intent"], "agent")
        r = brain.handle(SID, "namjari fee koto", self.p, cfg=self.cfg([]), send=False)
        self.assertEqual(r["intent"], "gov_guide")        # single govt request keeps the verified fast path


class TestConfig(unittest.TestCase):
    def test_v3_ai_config_migrates(self):
        old = {"ai": {"provider": "gemini", "api_key": "abc", "model": "gemini-x"}}
        with open(be.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(old, f)
        cfg = be.load_config()
        self.assertEqual(llm.configured_chain(cfg)[0][:3], ("gemini", "abc", "gemini-x"))
        be.save_config(be.load_config() | {"ai": be.DEFAULT_CONFIG["ai"]})


class TestPersonal(unittest.TestCase):
    def test_parse_when(self):
        now = datetime(2026, 12, 10, 21, 0)
        self.assertEqual(personal.parse_when("kal sokal 7ta", now), datetime(2026, 12, 11, 7, 0))
        self.assertEqual(personal.parse_when("in 2 hours", now), datetime(2026, 12, 10, 23, 0))
        self.assertEqual(personal.parse_when("2027-01-05 18:30", now), datetime(2027, 1, 5, 18, 30))

    def test_exam_date(self):
        t = date(2026, 12, 10)
        self.assertEqual(personal.parse_exam_date("20 din por", t), date(2026, 12, 30))
        self.assertEqual(personal.parse_exam_date("15 jan", t), date(2027, 1, 15))
        self.assertIsNone(personal.parse_exam_date("soon", t))

    def test_plan(self):
        p = personal.study_plan(date.today() + timedelta(days=10), ["Physics"])
        self.assertEqual(len(p["plan"]), 10)
        self.assertIn("mock", p["plan"][-1]["task"].lower())


class TestCareer(unittest.TestCase):
    def test_requires_source(self):
        be.init_db()
        with self.assertRaises(ValueError):
            career.add("job", "X", "Y", "2030-01-01", "", "")

    def test_samples_flagged(self):
        be.init_db()
        career.add("job", "SAMPLE test", "Org", (date.today() + timedelta(days=3)).isoformat(), "u", "src", sample=True)
        self.assertTrue(all("[SAMPLE]" in career.sms_line(r) for r in career.search("sample test") if r["sample"]))


if __name__ == "__main__":
    unittest.main()
