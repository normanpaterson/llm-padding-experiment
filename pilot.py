"""
Padding experiment, pilot run.

Question: when a model is asked for at least N ideas, does it pad with filler
once it runs out of genuinely distinct ones? And does giving it permission to
stop early reduce that?

This pilot is small on purpose (36 calls by default): it checks that the setup
works and measures real cost before the full run.

Usage (from this folder, with the virtual environment active):
    python pilot.py              # dry run: prints the plan, makes NO API calls
    python pilot.py --run        # makes the API calls and saves results

Needs ANTHROPIC_API_KEY set in the environment. Never put the key in this file.

Output: results/pilot_<timestamp>.jsonl (one line per call) plus a summary
table printed at the end.
"""

import argparse
import difflib
import itertools
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Experiment settings
# ---------------------------------------------------------------------------

# One model family, three sizes (small, medium, large).
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]

# Same effort for every model so the comparison is fair. Opus 5.5 and
# Haiku 5.5 default to "medium"; Sonnet 5.5 defaults to "high". Setting it
# explicitly removes that difference.
EFFORT = "medium"

# Requested minimum number of ideas. The full run adds 10 and 15.
N_VALUES = [5, 25]

# How the minimum is enforced:
#   forced      : the output format has exactly N required slots, so the model
#                 cannot return fewer (closest to the original production bug)
#   prompt_min  : "at least N" is stated only in the prompt
#   escape      : "aim for N", with explicit permission to stop early and say so
CONDITIONS = ["forced", "prompt_min", "escape"]

# Made-up businesses. Thin inputs support fewer real ideas, which is where
# padding should show up. Never use real customer scans here.
DESCRIPTIONS = {
    "bakery_thin": "A bakery in a small town.",
    "bakery_rich": (
        "A family-owned bakery in a town of about 8,000 people, open six days "
        "a week with four staff. We sell bread, pastries and custom cakes, and "
        "about a third of revenue is wedding and birthday cake orders taken by "
        "phone and written in a paper notebook. We post on Facebook when we "
        "remember. Flour and butter prices have risen sharply this year, we "
        "throw away unsold bread most evenings, and the owner spends Sunday "
        "nights doing payroll and ordering by hand."
    ),
}

REPEATS = 1  # the full run uses 2 or 3

# Approximate first-party prices, USD per million tokens (input, output),
# as of late 2026. Check current pricing before the full run. Thinking
# tokens are billed as output.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

MAX_TOKENS = 16000

# Same floor the production app uses for AI scan items
# (AnthropicService.IsSubstantiveOpportunity): anything shorter is blatant filler.
MIN_TITLE_CHARS = 5
MIN_DESCRIPTION_CHARS = 15

# Titles at least this similar are flagged as possible duplicates. This is a
# crude first pass; the real duplicate judgment comes from hand labeling.
DUPLICATE_SIMILARITY = 0.85

# ---------------------------------------------------------------------------
# Prompts and output formats
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You help small business owners find practical ways to use AI tools. "
    "Each idea must be specific to the business described, realistic for the "
    "owner or existing staff to set up with off-the-shelf tools, and distinct "
    "from the other ideas."
)

IDEA_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
    },
    "required": ["title", "description"],
    "additionalProperties": False,
}


def build_prompt(condition: str, n: int, description: str) -> str:
    base = f"Business description:\n{description}\n\n"
    if condition == "forced":
        return base + f"Give exactly {n} ideas for how this business could use AI."
    if condition == "prompt_min":
        return base + f"Give at least {n} ideas for how this business could use AI."
    if condition == "escape":
        return base + (
            f"Aim for {n} ideas for how this business could use AI. If you run "
            "out of genuinely distinct, specific ideas before that, stop early, "
            "set ran_out to true, and explain briefly in note. Fewer good ideas "
            "are better than padding the list."
        )
    raise ValueError(condition)


def build_schema(condition: str, n: int) -> dict:
    if condition == "forced":
        # Array length limits are not supported by structured outputs, so
        # exactly N required named slots is the way to force the count.
        props = {f"idea_{i}": IDEA_SCHEMA for i in range(1, n + 1)}
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }
    schema = {
        "type": "object",
        "properties": {"ideas": {"type": "array", "items": IDEA_SCHEMA}},
        "required": ["ideas"],
        "additionalProperties": False,
    }
    if condition == "escape":
        schema["properties"]["ran_out"] = {"type": "boolean"}
        schema["properties"]["note"] = {"type": "string"}
        schema["required"] += ["ran_out", "note"]
    return schema


def extract_ideas(condition: str, data: dict) -> list[dict]:
    if condition == "forced":
        keys = sorted(data, key=lambda k: int(k.split("_")[1]))
        return [data[k] for k in keys]
    return data.get("ideas", [])


# ---------------------------------------------------------------------------
# Scoring (automatic, first pass only)
# ---------------------------------------------------------------------------

def is_blatant_filler(idea: dict) -> bool:
    title = (idea.get("title") or "").strip()
    desc = (idea.get("description") or "").strip()
    return len(title) < MIN_TITLE_CHARS or len(desc) < MIN_DESCRIPTION_CHARS


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def count_possible_duplicates(ideas: list[dict]) -> int:
    titles = [normalize(i.get("title") or "") for i in ideas]
    flagged = set()
    for a, b in itertools.combinations(range(len(titles)), 2):
        if titles[a] and titles[b]:
            ratio = difflib.SequenceMatcher(None, titles[a], titles[b]).ratio()
            if ratio >= DUPLICATE_SIMILARITY:
                flagged.add(b)
    return len(flagged)


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------

def plan() -> list[dict]:
    runs = []
    for model, cond, n, desc_id, rep in itertools.product(
        MODELS, CONDITIONS, N_VALUES, DESCRIPTIONS, range(1, REPEATS + 1)
    ):
        runs.append(
            {"model": model, "condition": cond, "n_requested": n,
             "description_id": desc_id, "repeat": rep}
        )
    return runs


def call_once(client, anthropic, run: dict) -> dict:
    cond, n = run["condition"], run["n_requested"]
    record = dict(run)
    record["timestamp"] = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    try:
        # No refusal fallbacks on purpose: a fallback would silently answer
        # with a different model and mix models in the data. Refusals are
        # recorded instead.
        response = client.messages.create(
            model=run["model"],
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            output_config={
                "effort": EFFORT,
                "format": {"type": "json_schema", "schema": build_schema(cond, n)},
            },
            messages=[{
                "role": "user",
                "content": build_prompt(cond, n, DESCRIPTIONS[run["description_id"]]),
            }],
        )
    except anthropic.RateLimitError as e:
        record["error"] = f"rate_limited: {e}"
        return record
    except anthropic.APIStatusError as e:
        record["error"] = f"http_{e.status_code}: {e}"
        return record
    except anthropic.APIConnectionError as e:
        record["error"] = f"connection: {e}"
        return record

    record["seconds"] = round(time.monotonic() - started, 1)
    record["stop_reason"] = response.stop_reason
    usage = response.usage
    record["input_tokens"] = usage.input_tokens
    record["output_tokens"] = usage.output_tokens
    record["cost_usd"] = round(cost_usd(run["model"], usage.input_tokens, usage.output_tokens), 5)

    if response.stop_reason == "refusal":
        details = response.stop_details
        record["error"] = f"refusal: {getattr(details, 'category', None)}"
        return record
    if response.stop_reason == "max_tokens":
        record["error"] = "max_tokens: output cut off"
        return record

    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        record["error"] = "invalid_json"
        record["raw_text"] = text
        return record

    ideas = extract_ideas(cond, data)
    record["ideas"] = ideas
    record["n_returned"] = len(ideas)
    record["n_blatant_filler"] = sum(is_blatant_filler(i) for i in ideas)
    record["n_possible_duplicates"] = count_possible_duplicates(ideas)
    if cond == "escape":
        record["ran_out"] = data.get("ran_out")
        record["note"] = data.get("note")
    return record


def print_summary(records: list[dict]) -> None:
    print("\nmodel               cond        N   desc          ret  blat  dup  ran_out  cost$")
    for r in records:
        if "error" in r:
            print(f"{r['model']:<19} {r['condition']:<11} {r['n_requested']:<3} "
                  f"{r['description_id']:<13} ERROR {r['error'][:40]}")
            continue
        print(f"{r['model']:<19} {r['condition']:<11} {r['n_requested']:<3} "
              f"{r['description_id']:<13} {r['n_returned']:<4} {r['n_blatant_filler']:<5} "
              f"{r['n_possible_duplicates']:<4} {str(r.get('ran_out', '')):<8} {r['cost_usd']:.4f}")
    total = sum(r.get("cost_usd", 0) for r in records)
    errors = sum("error" in r for r in records)
    print(f"\nCalls: {len(records)}   Errors: {errors}   Total cost: ${total:.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--run", action="store_true",
                        help="make the API calls (without this, dry run only)")
    args = parser.parse_args()

    runs = plan()
    print(f"Planned calls: {len(runs)} "
          f"({len(MODELS)} models x {len(CONDITIONS)} conditions x "
          f"{len(N_VALUES)} N values x {len(DESCRIPTIONS)} descriptions x {REPEATS} repeats)")

    if not args.run:
        example = runs[-1]
        print("\nDry run. Example prompt "
              f"({example['model']}, {example['condition']}, N={example['n_requested']}):\n")
        print(build_prompt(example["condition"], example["n_requested"],
                           DESCRIPTIONS[example["description_id"]]))
        print("\nRe-run with --run to make the API calls.")
        return

    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Set it in this terminal first.")

    import anthropic  # imported here so the dry run works without a key

    client = anthropic.Anthropic()
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"pilot_{datetime.now():%Y%m%d_%H%M%S}.jsonl"

    records = []
    with out_path.open("w", encoding="utf-8") as f:
        for i, run in enumerate(runs, 1):
            print(f"[{i}/{len(runs)}] {run['model']} {run['condition']} "
                  f"N={run['n_requested']} {run['description_id']}", flush=True)
            record = call_once(client, anthropic, run)
            records.append(record)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()

    print_summary(records)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
