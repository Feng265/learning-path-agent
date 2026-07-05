from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parent
MAIN_PATH = BACKEND_DIR / "main.py"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

spec = importlib.util.spec_from_file_location("learning_path_backend_main", MAIN_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Cannot load backend app from {MAIN_PATH}")

module = importlib.util.module_from_spec(spec)
sys.modules["learning_path_backend_main"] = module
spec.loader.exec_module(module)

app = module.app
