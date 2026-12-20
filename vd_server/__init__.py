"""Clean, bloat-free offline game server runtime for VD-Offline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
DATA = Path(__file__).resolve().parent / "data"
