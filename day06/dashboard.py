import runpy
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "day11" / "dashboard.py"
runpy.run_path(str(TARGET), run_name="__main__")
