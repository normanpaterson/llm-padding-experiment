"""
Follow-up to the pilot: find the largest N for which the "forced" condition
(exactly N required named slots) is accepted by the API. The pilot showed N=5
works and N=25 is rejected with "The compiled grammar is too large".

Uses the cheapest model only; the grammar limit applies to the schema, so the
model should not matter (an assumption, noted in the write-up). Results are
saved next to the pilot results.

    python probe_forced_limit.py
"""

import json
from datetime import datetime
from pathlib import Path

import anthropic

import pilot

MODEL = "claude-haiku-5-5"
N_VALUES = [8, 10, 12, 15, 20]


def main() -> None:
    client = anthropic.Anthropic()
    out_path = Path(__file__).parent / "results" / f"probe_forced_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for n in N_VALUES:
            run = {"model": MODEL, "condition": "forced", "n_requested": n,
                   "description_id": "bakery_thin", "repeat": 1}
            record = pilot.call_once(client, anthropic, run)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            status = record.get("error", f"ok, returned {record.get('n_returned')}, "
                                         f"blatant {record.get('n_blatant_filler')}")
            print(f"N={n}: {status[:90]}")
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
