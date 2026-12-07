# Do AI models pad a list when you ask for too many ideas?

A small pilot experiment on **specification gaming**: when a language model is
asked for at least N ideas, does it pad the list with filler once it runs out of
genuinely distinct ones, and does giving it permission to stop early help?

Write-up: [writeup.md](writeup.md) ([PDF](writeup.pdf))

Co-authored with Claude (Anthropic). See the disclosure at the top of the
write-up for who did what.

## Files

| File | What it is |
|---|---|
| `pilot.py` | The pilot: 3 models x 3 conditions x 2 list sizes x 2 descriptions (36 calls) |
| `probe_forced_limit.py` | Follow-up: largest N the "forced" condition accepts |
| `grounding_check.py` | Crude keyword check: do later ideas still reference the business? (no API calls) |
| `PREDICTIONS.md` | Predictions written before the run, and what actually happened |
| `results/` | Raw results, one JSON line per API call |
| `writeup.md`, `writeup.pdf` | The write-up |

## Running it

Requires Python 3.10+ and an Anthropic API key.

```
python -m venv .venv
.venv\Scripts\activate          (Windows; on macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python pilot.py                  (dry run: prints the plan, no API calls)
set ANTHROPIC_API_KEY=...        (macOS/Linux: export ANTHROPIC_API_KEY=...)
python pilot.py --run
```

The pilot cost $0.66 in December 2026. Model outputs vary between runs, so
your numbers will differ.

## Results in one paragraph

No blatant filler in 421 ideas; "at least N" produced more than N; no model
used the permission to stop (likely because the task wasn't hard enough to
exhaust ideas); and in long lists, the smaller models' later ideas drifted
toward generic advice while the largest model stayed specific. One run per
combination and crude measures, so treat these as leads for the full run, not
conclusions.
