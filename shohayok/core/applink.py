"""
Operator connectors.

AppLinkProvider talks to Banglalink's Applink platform (https://api.applink.com.bd)
using the request formats in the Applink developer docs (dev.applink.com.bd/docs):
  SMS          POST /sms/send
  OTP          POST /otp/request, /otp/verify   (verify also registers the subscriber)
  Subscription POST /subscription/send (action "1" = subscribe, "0" = unsubscribe)
               POST /subscription/query-base, /subscription/getSubscriberChargingInfo
  CaaS         POST /caas/direct/debit -> OTP to user, POST /caas/otp/verify
  USSD         POST /ussd/send (mt-cont / mt-fin)
Every response carries statusCode: S = success, P = partial/pending, E = error.

MockProvider behaves the same way without the network, so the whole app can be
demonstrated before the Applink app is approved.
"""

import json
import random
import time
import urllib.error
import urllib.request

from . import backend as be


class ProviderError(Exception):
    pass


# ---------------------------------------------------------------------------
class MockProvider:
    name = "mock"

    def __init__(self, cfg=None):
        self.cfg = cfg or be.load_config()

    def send_sms(self, sub_ids, text):
        be.log("mock", "sms/send", f"{len(sub_ids)} recipient(s): {text[:90]}")
        return {"sent": len(sub_ids), "failed": 0}

    def request_otp(self, sub_id):
        ref = f"MOCK{int(time.time() * 1000)}{random.randint(100, 999)}"
        code = f"{random.randint(0, 999999):06d}"
        be.save_otp(ref, sub_id, code, "subscription")
        be.log("mock", "otp/request", f"{sub_id} -> code {code}")
        return {"ref": ref, "debug_code": code}

    def verify_otp(self, ref, code):
        sub_id = be.check_otp(ref, code)          # raises ValueError on wrong/expired
        be.log("mock", "otp/verify", f"{sub_id} REGISTERED")
        return {"subscriptionStatus": "REGISTERED", "subscriberId": sub_id}

    def subscribe(self, sub_id):
        be.log("mock", "subscription/send", f"{sub_id} action=1")
        return "REGISTERED"

    def unsubscribe(self, sub_id):
        be.log("mock", "subscription/send", f"{sub_id} action=0")
        return "UNREGISTERED"

    def base_size(self):
        return be.dashboard_stats()["active"]

    def charging_info(self, sub_ids):
        return []   # mock billing is simulated by backend.simulate_billing_day

    def caas_debit(self, sub_id, amount, trx_id):
        ref = f"MOCKREF{trx_id}"
        code = f"{random.randint(0, 999999):06d}"
        be.save_otp(ref, sub_id, code, "caas")
        be.log("mock", "caas/direct/debit", f"{sub_id} {amount:.2f} BDT -> OTP {code}")
        return {"ref": ref, "statusCode": "P1003", "debug_code": code}

    def caas_verify(self, ref, otp, sub_id):
        be.check_otp(ref, otp)
        ok = random.random() < 0.92       # some users have low balance
        be.log("mock", "caas/otp/verify", f"{sub_id} -> {'S1000' if ok else 'E1308'}")
        if not ok:
            raise ProviderError("E1308: insufficient balance")
        return "S1000"

    def ussd_send(self, session_id, sub_id, text, final):
        be.log("mock", "ussd/send", f"{'mt-fin' if final else 'mt-cont'} {session_id}: {text[:60]}")
        return True

    def test_connection(self):
        return "Mock sandbox ready. Nothing is really sent or charged."


# ---------------------------------------------------------------------------
class AppLinkProvider:
    name = "applink"

    def __init__(self, cfg):
        self.c = cfg["applink"]
        if not self.c.get("app_id") or not self.c.get("password"):
            raise ProviderError("Applink App ID and API key are empty. Fill them in the Applink Settings tab.")

    # ---- transport ----
    def _post(self, path, payload):
        url = self.c["base_url"].rstrip("/") + path
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": "application/json;charset=utf-8",
                                              "Accept": "application/json"})
        shown = {k: ("***" if k == "password" else v) for k, v in payload.items()}
        be.log("applink", path, json.dumps(shown)[:600])
        try:
            with urllib.request.urlopen(req, timeout=float(self.c.get("timeout_sec", 20))) as r:
                text = r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
        except Exception as e:
            be.log("applink", "network-error", repr(e))
            raise ProviderError(f"Could not reach Applink: {e}")
        be.log("applink", path + " <-", text[:600])
        try:
            return json.loads(text)
        except ValueError:
            raise ProviderError(f"Applink returned non-JSON: {text[:200]}")

    def _auth(self):
        return {"applicationId": self.c["app_id"], "password": self.c["password"]}

    @staticmethod
    def _status(resp):
        return str(resp.get("statusCode", ""))

    def _require(self, resp, allowed=("S",)):
        code = self._status(resp)
        if not code.startswith(allowed):
            raise ProviderError(f"{code}: {resp.get('statusDetail', 'request failed')}")
        return code

    # ---- SMS ----
    def send_sms(self, sub_ids, text):
        if not sub_ids:
            return {"sent": 0, "failed": 0}
        sent = failed = 0
        for i in range(0, len(sub_ids), 100):          # send in batches
            batch = sub_ids[i:i + 100]
            payload = {"version": "1.0", **self._auth(), "message": text,
                       "destinationAddresses": [be.to_tel(s) for s in batch],
                       "deliveryStatusRequest": "1"}
            if self.c.get("source_address"):
                payload["sourceAddress"] = self.c["source_address"]
            resp = self._post("/sms/send", payload)
            self._require(resp, ("S", "P"))
            for d in resp.get("destinationResponses", []) or []:
                if str(d.get("statusCode", "")).startswith("S"):
                    sent += 1
                else:
                    failed += 1
            if not resp.get("destinationResponses"):
                sent += len(batch)
        return {"sent": sent, "failed": failed}

    # ---- OTP (subscription sign-up from the app) ----
    def request_otp(self, sub_id):
        payload = {**self._auth(), "subscriberId": be.to_tel(sub_id),
                   "applicationMetaData": {"client": "MOBILEAPP", "device": "desktop",
                                           "os": "windows", "appCode": "shohayok"}}
        resp = self._post("/otp/request", payload)
        self._require(resp)
        return {"ref": resp.get("referenceNo", ""), "debug_code": None}

    def verify_otp(self, ref, code):
        resp = self._post("/otp/verify", {**self._auth(), "referenceNo": ref, "otp": code.strip()})
        self._require(resp)
        return {"subscriptionStatus": resp.get("subscriptionStatus", "REGISTERED"),
                "subscriberId": be.from_tel(resp.get("subscriberId", ""))}

    # ---- Subscription ----
    def _sub_action(self, sub_id, action):
        resp = self._post("/subscription/send",
                          {**self._auth(), "subscriberId": be.to_tel(sub_id), "action": action})
        self._require(resp)
        return resp.get("subscriptionStatus", "")

    def subscribe(self, sub_id):
        return self._sub_action(sub_id, "1")

    def unsubscribe(self, sub_id):
        return self._sub_action(sub_id, "0")

    def base_size(self):
        resp = self._post("/subscription/query-base", self._auth())
        self._require(resp)
        return int(resp.get("baseSize", "0") or 0)

    def charging_info(self, sub_ids):
        out = []
        for i in range(0, len(sub_ids), 10):           # API limit: 10 per request
            resp = self._post("/subscription/getSubscriberChargingInfo",
                              {**self._auth(), "subscriberIds": [be.to_tel(s) for s in sub_ids[i:i + 10]]})
            self._require(resp, ("S", "P"))
            out.extend(resp.get("destinationResponses", []) or [])
        return out

    # ---- CaaS (one-time payment) ----
    def caas_debit(self, sub_id, amount, trx_id):
        payload = {**self._auth(), "externalTrxId": str(trx_id), "amount": f"{amount:.2f}",
                   "paymentInstrumentName": "Mobile Account", "subscriberId": be.to_tel(sub_id),
                   "Currency": "BDT"}
        resp = self._post("/caas/direct/debit", payload)
        code = self._require(resp, ("S", "P"))
        return {"ref": resp.get("requestCorrelator", ""), "statusCode": code, "debug_code": None}

    def caas_verify(self, ref, otp, sub_id):
        resp = self._post("/caas/otp/verify", {**self._auth(), "referenceNo": ref, "otp": otp.strip(),
                                                "sourceAddress": be.to_tel(sub_id)})
        return self._require(resp, ("S", "P"))

    # ---- USSD ----
    def ussd_send(self, session_id, sub_id, text, final):
        payload = {"version": "1.0", **self._auth(), "message": text, "sessionId": session_id,
                   "ussdOperation": "mt-fin" if final else "mt-cont",
                   "destinationAddress": be.to_tel(sub_id), "encoding": "440"}
        self._require(self._post("/ussd/send", payload))
        return True

    def test_connection(self):
        try:
            n = self.base_size()
        except ProviderError as e:
            return f"Applink answered with an error: {e}"
        return f"Connected to Applink. Current subscriber base: {n}"


def has_credentials(cfg):
    a = cfg.get("applink", {})
    return bool(a.get("app_id")) and bool(a.get("password"))


def effective_mode(cfg):
    """'auto' (default): live Applink when an App ID and API key are saved, demo otherwise."""
    mode = cfg.get("provider_mode", "auto")
    if mode == "auto":
        return "applink" if has_credentials(cfg) else "mock"
    return mode


def get_provider(cfg=None):
    cfg = cfg or be.load_config()
    if effective_mode(cfg) == "applink":
        return AppLinkProvider(cfg)
    return MockProvider(cfg)
