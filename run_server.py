"""
Shohayok production server (no window). Use this on a VPS so Applink can reach you 24/7.

    python run_server.py --port 8080

It starts the Applink callback server (USSD, SMS, subscription, payment callbacks)
and the automation engine (daily quiz, parent reports, reminders, billing sync, weather watch).
Settings come from data/config.json (create them once with the desktop console, or edit the file).
"""
import argparse
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shohayok import APP_NAME, VERSION  # noqa: E402
from shohayok.core import applink as al, backend as be, scheduler, server  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=f"{APP_NAME} server")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--no-jobs", action="store_true", help="only serve callbacks, do not run automations")
    args = ap.parse_args()
    be.init_db()
    cfg = be.load_config()
    host = args.host or cfg["server"]["host"]
    port = args.port or cfg["server"]["port"]
    factory = lambda: al.get_provider(be.load_config())  # noqa: E731
    srv = server.CallbackServer(factory)
    srv.start(host, port)
    mode = al.effective_mode(cfg)
    print(f"{APP_NAME} {VERSION} · provider: {mode} · callbacks on http://{host}:{port}")
    print("Paths: /ussd/receive /sms/receive /subscription/notify /caas/chargingNotification /sms/report /health")
    stop = {"now": False}
    signal.signal(signal.SIGINT, lambda *a: stop.update(now=True))
    signal.signal(signal.SIGTERM, lambda *a: stop.update(now=True))
    last = 0
    while not stop["now"]:
        if not args.no_jobs and time.time() - last >= 60:
            last = time.time()
            for name, result in scheduler.tick(factory):
                print(time.strftime("%H:%M"), name, "->", result)
        time.sleep(1)
    srv.stop()
    print("stopped")


if __name__ == "__main__":
    main()
