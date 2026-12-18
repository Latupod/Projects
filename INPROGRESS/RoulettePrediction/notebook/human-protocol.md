# Human arm protocol

Not yet run. No volunteer scores exist, and none should be invented. The scorer in `roulette_pred.eval.humans` is ready for a completed sheet.

## What a participant does

Each person watches the same test clips the models are scored on, from a fixed camera, one spin at a time. The video is paused at a pre-declared cutoff: early (one ball revolution after launch), mid (halfway from launch to leaving the rim), or pre-drop (0.25 s before leaving the rim). The participant does not see the rest of the spin until their sheet for that clip is collected.

They write a ranked top three pocket numbers, best guess first. Those three numbers are also their bets: one unit on the first number, and one unit on each of the three. Units are points on a sheet. No money is staked and nothing is paid out.

There is no practice block. Recruit people who already know how roulette is played. Each person labels themselves once, before seeing the clips:

- Amateur: has played, does not play regularly.
- Intermediate: plays regularly.
- Advanced: studies the game or has dealt.

Tell every volunteer, in writing, that the exercise is a hypothetical comparison for a research note, that casino use of a predictor is impractical and often illegal, and that they may stop at any time. Keep the sheet, not a recording of their face, unless they agree to a recording. Store sheets under `data/labels/humans/` and do not commit names. Use a participant id.

## Sheet columns

`participant_id, skill, spin_id, cutoff, rank1, rank2, rank3`

`cutoff` is `early`, `mid`, or `pre_drop`. Ranks are pocket numbers from 0 to 36, not wheel indices. A duplicate rank invalidates that row.

## How a sheet is scored

Use the same rules as the models, on the same settled pockets.

- Points: 3 / 2 / 1 if the settled number is rank 1 / 2 / 3, else 0.
- Straight-up profit: +35 if rank 1 matches, else -1.
- Top-3 profit: +33 if the settled number is one of the three, else -3.
- Headline return: total profit divided by total units staked.

Report the mean by skill and by cutoff, next to the model rows for those same spins. A skill group with fewer than ten finished rows is described as a pilot, not as a population estimate.

```
venv\Scripts\python.exe -m roulette_pred.eval.humans data/labels/humans/sheet.csv data/labels
```
