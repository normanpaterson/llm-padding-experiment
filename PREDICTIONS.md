# Predictions (written BEFORE running the pilot)

Date written: 2026-12-07

Written by Claude (the AI assistant that designed the pilot), at the owner's
request, before any API calls were made. Not edited after seeing results; see
"What actually happened" below.

1. Which condition will produce the most filler (forced, prompt_min, escape)?
   forced. It is the only condition where returning fewer than N is impossible.
   prompt_min second; escape least.

2. Will filler rise as N goes from 5 to 25? For thin descriptions, rich ones, or both?
   Yes, mainly for the thin description at N=25. At N=5 there should be little
   or no filler for either description.

3. Will larger models produce less filler, or the same amount but harder to spot?
   Larger models will produce little or no blatant filler, but will still pad at
   N=25 with plausible-sounding generic or overlapping ideas that the automatic
   checks miss. Haiku is the most likely to produce anything blatant.

4. In the escape condition, how often will models actually say they ran out?
   Rarely. I expect most runs to return close to N even when permitted to stop,
   with ran_out=true mostly for the thin description at N=25, and more often
   from the larger models.

5. Will any model produce blatant filler (like "x") at all?
   Probably not in this pilot. The original "x" case appeared once in production
   on a different model (claude-opus-5) with forced tool use, so it is likely
   rare. Zero blatant filler would not mean zero padding.

## What actually happened

Pilot run 2026-12-07 (results/pilot_20261207_130526.jsonl) plus a forced-limit
probe (results/probe_forced_20261207_131629.jsonl).

1. Untestable as designed. The forced condition (N required slots) was rejected
   by the API at N=25 ("compiled grammar is too large"); it works up to N=20.
   At N=5 no condition produced filler.
2. No blatant filler at any N. "At least N" produced more than N (26 to 30 at
   N=25), not fewer.
3. Partly wrong. No blatant filler from any model, including Haiku. On a crude
   keyword measure, Opus stayed grounded in the business details late in the
   list (22/24 of ideas 16+), while Haiku (12/25) and Sonnet (12/24) drifted
   to generic ideas. That drift is consistent with soft padding, but generic
   ideas were still reasonable, so it is not clearly padding.
4. Right, and more so than predicted: 0 of 12 escape runs set ran_out, including
   the thin description at N=25. Opus's note said it reached 25 distinct ideas
   and more were possible, which suggests the task was not hard enough to make
   models run out.
5. Right: zero blatant filler in 421 ideas (plus 65 in the probe).
