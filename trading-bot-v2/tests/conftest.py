import os
import sys
from pathlib import Path

# Ensure Python can import from 'trading-bot-v2' subpackages like 'trading', 'database', 'utils'
ROOT = Path(__file__).resolve().parents[1]  # trading-bot-v2/tests
PKG_ROOT = ROOT.parent / 'trading-bot-v2'
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

