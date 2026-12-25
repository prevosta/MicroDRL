"""The real view.py and missions.py if they are there, otherwise stand-ins of the same shape."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent / "stand_in"))
