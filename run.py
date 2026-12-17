"""
Shohayok (desktop).

    python run.py              start screen: choose Banglalink/Operator or Customer
    python run.py --admin      straight to the operator sign-in (control center)
    python run.py --customer   straight to the customer sign-in

One click on Windows: double-click "Shohayok.pyw" (or "Start Shohayok.bat").
VS Code: press F5 and pick a launch option, or open run.py and press the Run button.
Needs only Python 3.9+ from python.org (Tkinter included). No pip install.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shohayok.ui.launcher import main  # noqa: E402

if __name__ == "__main__":
    args = [a.lower() for a in sys.argv[1:]]
    start = "admin" if "--admin" in args else "customer" if "--customer" in args else None
    main(start)
