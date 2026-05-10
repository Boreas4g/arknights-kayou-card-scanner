from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from card_vision import CARD_DIR, CARD_INDEX_PATH, PIC_DIR, build_card_library


def main() -> None:
    records = build_card_library(PIC_DIR, CARD_DIR, CARD_INDEX_PATH)
    print(f"Built {len(records)} cards")
    print(f"Images: {CARD_DIR}")
    print(f"Index: {CARD_INDEX_PATH}")


if __name__ == "__main__":
    main()

