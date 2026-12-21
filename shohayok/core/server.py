"""
Applink callback server. Applink calls these URLs on your public address:

  POST /ussd/receive                 customer dialled the code / chose a menu
  POST /sms/receive                  customer sent an SMS (handled by the Brain)
  POST /subscription/notify          REGISTERED / UNREGISTERED changes
  POST /caas/chargingNotification    one-time payment result
  POST /sms/report                   SMS delivery report
  GET  /health                       health check for your server monitor
Every reply is {"statusCode": "S1000", "statusDetail": "Success"}.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import backend as be, brain, ussd

OK = {"statusCode": "S1000", "statusDetail": "Success"}


class _Handler(BaseHTTPRequestHandler):
    provider_factory = None

    def log_message(self, *a):
        pass

    def _reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json;charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        be.log("callback", "GET " + self.path.split("?")[0], f"from {self.headers.get('User-Agent', '')[:60]}")
        self._reply({"service": "Shohayok Applink callbacks", "status": "running", **OK})

    def do_HEAD(self):                     # some URL validators only send HEAD
        self.send_response(200)
        self.send_header("Content-Type", "application/json;charset=utf-8")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Allow", "GET, HEAD, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        raw = ""
        try:
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
            p = json.loads(raw) if raw.strip() else {}
            if not isinstance(p, dict):
                p = {"_raw": raw[:300]}
        except Exception:
            p = {"_raw": raw[:300]}          # validators may send test bodies: still answer 200 OK
        path = self.path.split("?")[0].rstrip("/")
        be.log("callback", path, json.dumps(p, ensure_ascii=False)[:600])
        self._reply(OK)
        threading.Thread(target=self._process, args=(path, p), daemon=True).start()

    @staticmethod
    def route(path, p):
        """Which callback is this? Uses the path (any case, short aliases) and, for the bare
        domain or unknown paths, the payload fields Applink sends."""
        q = (path or "").lower().rstrip("/")
        table = [("ussd", ("/ussd/receive", "/ussd")), ("sms", ("/sms/receive", "/sms")),
                 ("subscription", ("/subscription/notify", "/subscription", "/sub")),
                 ("caas", ("/caas/chargingnotification", "/caas/notify", "/caas", "/charging")),
                 ("report", ("/sms/report", "/report"))]
        for name, paths in table:
            if any(q.endswith(x) for x in paths):
                return name
        if "ussdOperation" in p or "sessionId" in p:
            return "ussd"
        if "deliveryStatus" in p:
            return "report"
        if "externalTrxId" in p or "internalTrxId" in p or "paidAmount" in p:
            return "caas"
        if "message" in p and "sourceAddress" in p:
            return "sms"
        if "subscriberId" in p and ("status" in p or "frequency" in p):
            return "subscription"
        return None

    def _process(self, path, p):
        try:
            provider = self.provider_factory()
            kind = self.route(path, p)
            if kind == "ussd":
                ussd.handle(str(p.get("sessionId", "")), be.from_tel(p.get("sourceAddress", "")),
                            p.get("message", ""), p.get("ussdOperation", "mo-cont"), provider, send=True)
            elif kind == "sms":
                brain.handle(be.from_tel(p.get("sourceAddress", "")), p.get("message", ""), provider, "sms")
            elif kind == "subscription":
                be.handle_subscription_notification(p)
            elif kind == "caas":
                be.handle_charging_notification(p, provider)
            elif kind == "report":
                be.log("callback", "delivery", f"{p.get('destinationAddress')} {p.get('deliveryStatus')}")
            elif p:
                be.log("callback", "unrouted", f"{path}: {json.dumps(p, ensure_ascii=False)[:200]}")
        except Exception as e:
            be.log("callback", "error", f"{path}: {e!r}")


class CallbackServer:
    def __init__(self, provider_factory):
        self.provider_factory = provider_factory
        self.httpd = None

    @property
    def running(self):
        return self.httpd is not None

    def start(self, host, port):
        if self.httpd:
            return
        handler = type("H", (_Handler,), {"provider_factory": staticmethod(self.provider_factory)})
        self.httpd = ThreadingHTTPServer((host, int(port)), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        be.log("server", "start", f"{host}:{port}")

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
            be.log("server", "stop", "")
