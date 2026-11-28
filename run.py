#!/usr/bin/env python3
"""One-command entry point:  python3 run.py   (writes output/note_1.json ... note_6.json)

Standard library only. Extra options: python3 run.py --help
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from symptom_coder.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
