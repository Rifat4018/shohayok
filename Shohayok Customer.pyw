# Double-click to open Shohayok without a terminal window (Windows, Python from python.org).
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.argv = [os.path.join(HERE, "run.py")] + ([ "--customer" ] if "--customer" else [])
runpy.run_path(os.path.join(HERE, "run.py"), run_name="__main__")
