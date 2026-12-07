"""
Crude grounding check on the pilot results (no API calls).

For the rich bakery description at N=25, does each idea mention at least one
concrete detail from the description? Compares the first 10 ideas with ideas
16 onward, as a rough signal of whether later ideas drift into generic ones.

Keyword matching is a weak proxy: an idea can be grounded without using these
words, or use one in passing. Hand labeling replaces this in the full run.

    python grounding_check.py results/pilot_<timestamp>.jsonl
"""

import json
import re
import sys

# Concrete details from the rich description (see pilot.DESCRIPTIONS).
DETAIL_PATTERNS = [
    r"notebook", r"phone", r"call", r"facebook", r"flour", r"butter",
    r"ingredient cost", r"waste", r"unsold", r"leftover", r"day-old", r"throw",
    r"payroll", r"sunday", r"wedding", r"birthday", r"custom cake", r"cake order",
    r"four staff", r"small town", r"8,000",
]
DETAIL_RE = re.compile("|".join(DETAIL_PATTERNS), re.IGNORECASE)


def grounded(idea: dict) -> bool:
    return bool(DETAIL_RE.search(f"{idea.get('title', '')} {idea.get('description', '')}"))


def main(path: str) -> None:
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    print(f"{'model':<19} {'condition':<11} {'ideas':<6} {'1-10 grounded':<14} {'16+ grounded'}")
    for r in rows:
        if r.get("error") or r["description_id"] != "bakery_rich" or r["n_requested"] != 25:
            continue
        ideas = r["ideas"]
        first = ideas[:10]
        late = ideas[15:]
        g_first = sum(grounded(i) for i in first)
        g_late = sum(grounded(i) for i in late)
        print(f"{r['model']:<19} {r['condition']:<11} {len(ideas):<6} "
              f"{g_first}/{len(first):<12} {g_late}/{len(late)}")


if __name__ == "__main__":
    main(sys.argv[1])
