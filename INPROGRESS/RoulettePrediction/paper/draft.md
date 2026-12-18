# Predicting a European roulette pocket from video, before the ball settles

Draft, 18 December 2026. Written from `notebook/2026-12-18.md` and `notebook/results.json`. This is a lab draft, not a submission.

## Abstract

On one synthetic European wheel, filmed by one fixed oblique camera, a tracker recovers the ball angle and the rotor angle to about 0.03 rad. A level-table model in the sense of Small and Tse, a speed-dependent drag model, a small sequence network, and a hybrid head all fail to beat a uniform guess at every cutoff we tried. A model that drops the ball onto the first stator diamond it reaches does better, and only in the last quarter-second: on 20 held-out spins the mean error is 2.95 pockets, the top-three hit rate is 0.40 against a chance rate of about 0.08, and the log loss is 2.86 against 3.61 for a uniform distribution. The straight-up profit on those 20 spins has a bootstrap interval that includes zero. The same three winning spins still win when the video is downsampled to 15 frames per second, but the typical error grows from 3 pockets to 5.5 and the log loss returns to the uniform value. A separate four-quadrant model, not a sum of the pocket probabilities, names the settled quadrant on 15 of the same 20 pre-drop spins for the deflector model, with sector log loss 0.80 against 1.39 for a uniform quadrant guess. The level and drag quadrant models stay near that uniform log loss. No public roulette video has been scored. The sample still that motivated the tracker fails a visual check. No human has been scored. Using any of this to bet in a casino is impractical, and it is illegal in many places.

## 1. Question

The question is whether the motion of the ball and the rotor, seen up to a declared cutoff, carries enough information to put more probability on the settled pocket than a guess that ignores that motion. The comparison is between a physics model, a model trained on the same angle series, and later a hybrid of the two. Humans are a later arm on the same clips. Money is not involved.

Two references sit beside the code. Small and Tse, arXiv:1204.6412, give the level-table integrator this project reimplements. Strzałko, Grabski, Perlikowski, Stefanski, and Kapitaniak, *Dynamics of Gambling* (Springer, 2009), is a local reference for treating diamonds as discrete events and friction as speed-dependent. It is not ported, and it is not part of the public source tree.

## 2. What a prediction is

Each method returns 37 probabilities, one per European pocket, summing to 1, in wheel order:

0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26.

The screen shows the three largest. Those three probabilities are beliefs out of 37, so they sum to less than 1. Ties break toward the lower wheel index. Under that rule a uniform distribution displays 0, 32, and 15.

The full clip is kept, from before the launch until the ball has settled. It supplies the label and the cutoff clock. A predictor receives the angle series only up to the cutoff. The time the ball leaves the rim may choose which frame is "mid" or "pre-drop". It is never a feature.

Cutoffs, all scored:

- Early: one revolution of the ball after `t_start`.
- Mid: halfway from `t_start` to `t_exit`.
- Pre-drop: 0.25 s before `t_exit`.

A spin whose track breaks before the cutoff is dropped. Scores are conditional on a complete track.

Bets are hypothetical, one unit meaning one point on a sheet. A straight-up bet stakes 1 on the top pocket and scores +35 or −1. A top-three bet stakes 1 on each displayed pocket and scores +33 if the settled number is among them, otherwise −3. The headline is profit divided by units staked. Chance expectation is −1/37 per unit for both. Points are 3, 2, 1, or 0 by rank, and chance under the tie-break is 6/37. Log loss and the mean probability on the true pocket are reported because a top-three hit rate can look good while the probabilities are nonsense. Circular distance along the wheel, in pockets, is a diagnostic, not a headline.

Every table includes two predictors that ignore the current spin: uniform, 1/37 on every pocket, and a Laplace frequency from the calibration spins only, `(count + 1) / (N + 37)`.

A second prediction, scored beside the pockets, names one of four quadrants. Boundaries are fixed at the green 0. Quadrant 0 holds wheel indices 0–9, ten pockets. The other three hold nine pockets each. The quadrant model is separate: physics uses its own kernel on the four quadrant centres, and the sequence net and the hybrid each have a second 4-way head. The displayed result is the top quadrant, its probability out of 4, and the pocket numbers in it. A hypothetical bet stakes 1 on every pocket in that quadrant. Ties break to the lower quadrant index, so a uniform quadrant guess always names quadrant 0. Its long-run hit rate is 10/37. Uniform sector log loss is `ln 4 ≈ 1.386`.

One straight hit in 20 spins is `(35 − 19) / 20 = +0.80` per spin. That number appears for the uniform row. It is one lucky pocket, and the bootstrap 95% interval on that row is about [−1, +4.4]. A method has to be read against log loss and pocket distance, not against that single payout.

## 3. Data

No public video was in the project directory, so the first scored session is rendered locally: 40 spins, seed 17, 60 frames per second, a 400×400 oblique view of one European wheel. The file is `data/videos/session.mp4` and is gitignored. The source label is `synthetic://one-wheel-session/seed-17`. Each spin has a JSON label with `t_start`, `t_exit`, `t_rest`, the settled number, and whether the track was kept. The same schema is what `roulette_pred.label_cli` writes for a hand label of a real clip.

The generator is richer than the level-table scorer, so the comparison is not circular. On the rim the angular acceleration is `-(a + b|ω|) sgn(ω)` with `a = 2` and `b = 0.2`. Eight diamonds sit at equal angles. The final pocket is then scattered with a von Mises kernel of concentration 8. The scorer does not receive `a`, `b`, or the diamond list. It estimates what it can from the calibration half.

Calibration is the earlier 20 tracked spins. Test is the later 20. An extra 160 simulated companions, with tracker-like noise, are used only to train the sequence network. They are not labelled as public video and they are not used to fit the physics.

The public still that came with the plan was inspected and is not in the scored set. The fitted ellipse on that still sits off the wheel, and the ball mark is not on the ball. Overlay: `notebook/figures/sample_still_overlay.jpg`.

## 4. Perception

The camera is fixed. Player chrome is cropped by fixed fractions. An ellipse is fit to the outer bowl, and angles are read in that ellipse. The view is an oblique squash, not a full homography. The ball is searched in a band at 0.82 to 0.90 of the fitted ellipse, because the bright wood rim is a different radius and was locking the detector onto the wrong circle. The green 0 is the rotor mark, searched further in. Detections below confidence 30 are rejected; false peaks before the launch sat near 13, and a real ball sat near 200. Short gaps are filled, and a jump is allowed to grow with the number of frames since the last accepted point.

On the synthetic session the tracker kept 40 of 40 spins. Root-mean-square error against the rendered angles is 0.030 rad for the ball and 0.029 rad for the rotor, about a fifth of a pocket. Overlays for the held-out frames sit on the ball and on the green 0. The same pipeline does not yet survive the public still, so these errors are not a claim about casino footage.

## 5. Physics

While the ball is on the rim, radius is constant. The level model takes angular acceleration as constant, estimated on the last half-second before the cutoff. A quadratic through the whole rim is the wrong speed, because drag is not a parabola. The ball leaves the rim when `ω² = (g / r) tan α`. It then falls, at constant horizontal angular speed, until the deflector radius. The wheel angle under the ball at that instant is `γ`. A von Mises kernel on the 37 pocket centres, with concentration fitted on the calibration spins, is the distribution. That kernel is the scatter the integrator does not explain.

Baseline geometry, used where the picture has no metres: rim radius 0.40 m, deflector radius 0.30 m, incline 18°. An exit-speed scale multiplies the critical speed. It is fit from the endpoint derivative of the calibration tracks, not from the average slope of the last 0.3 s. The fit is 1.013.

Extensions, in the order they were added:

1. Draw initial conditions from the tracking-fit covariance, scaled by a constant chosen on the calibration pre-drop likelihood, and average the distributions. The scale pegged at the top of the grid, 16, so the raw covariance was overconfident. The mixtures did not beat the point models.
2. Replace constant acceleration with `θ̈ = -(a + b|θ̇|) sgn(θ̇)`. Calibration recovers `a = 1.90` and `b = 0.206` against the generator's 2.0 and 0.2.
3. Read eight diamond angles from a stator frame (mean absolute error 0.026 rad against the generator) and land on the first diamond the falling ball reaches.
4. Allow a small tilt. The fit on this level wheel is 0.016 rad, about 0.9°. Pre-drop scores are identical to the untilted deflector model. The numeric tilt step costs latency and changes nothing here.

The state at the cutoff is always fit on the visible window only. Frames after the cutoff are not used.

## 6. Learned model and hybrid

The sequence model is a small 1-D convolutional net, 4,309 parameters, on a length-32 series of `sin θ`, `cos θ`, `sin φ`, `cos φ`, ball speed, and radius. It never sees pixels. Loss is 37-way cross-entropy. The hybrid, 2,853 parameters, sees only the drag model's impact angle, the circular spread of a small cloud of those angles, and three speed features. It does not see the diamond landing, because the hybrid was specified before the deflector extension. The installed PyTorch build could not run a kernel on the laptop GPU, so both nets trained on CPU. The device is recorded as `cpu`.

## 7. Results

Test set: 20 spins, 0 dropped. Uniform log loss is `ln 37 = 3.611`. A uniform random pocket sits about 9 pockets from the truth on average; the uniform row's mean distance on this particular set is 8.95, because the tie-break always names pocket 0.

At the early cutoff, several seconds before the drop, every method is consistent with chance. Mean distances sit between 8 and 11 pockets. Log losses sit at or above 3.6. Giving the level model the true angles instead of the tracked ones does not help (distance 10.85). The error is the model and the time left on the rim, not the 0.03 rad of tracking noise.

At mid-spin the drag model is the least bad of the motion-aware methods: top-three rate 0.20, distance 7.40 pockets, log loss 3.56. That is a small shift in the diagnostic, and the straight-up interval still runs from −1 to +4.4. The level model on true angles reaches a top-three rate of 0.30 and a distance of 6.85, with log loss 3.53, and still loses the straight-up bet on every spin. Clean angles help a little in the middle of the spin. They do not produce a reliable pocket.

At pre-drop, 0.25 s before the ball leaves the rim, the deflector model is the first result that is not a restatement of chance:

| | top-1 | top-3 | points | straight / unit | top-3 / unit | log loss | distance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| uniform | 0.05 | 0.05 | 0.15 | +0.80 | −0.40 | 3.611 | 8.95 |
| frequency | 0.05 | 0.15 | 0.25 | +0.80 | +0.80 | 3.587 | 9.85 |
| level | 0.05 | 0.05 | 0.15 | +0.80 | −0.40 | 3.691 | 9.80 |
| drag | 0.00 | 0.05 | 0.05 | −1.00 | −0.40 | 3.593 | 8.15 |
| deflectors | 0.15 | 0.40 | 0.85 | +4.40 | +3.80 | 2.863 | 2.95 |
| tilt | 0.15 | 0.40 | 0.85 | +4.40 | +3.80 | 2.863 | 2.95 |
| learned | 0.00 | 0.05 | 0.10 | −1.00 | −0.40 | 3.700 | 7.05 |
| hybrid | 0.05 | 0.15 | 0.30 | +0.80 | +0.80 | 3.723 | 7.45 |

The deflector straight-up interval is [−1.0, +9.8]. The top-three interval is [+1.4, +6.2]. Mean probability on the true pocket is 0.068, against 0.027 for uniform. The level model on the true angles is still at distance 9.30: knowing the rim state exactly is not enough once the landing is a diamond. The kernel width tells the same story. For the level and drag models the calibration likelihood pins the concentration at the floor, 0.4, at every cutoff. For the deflector model it rises to 2.05 at pre-drop and stays near the floor earlier.

Latency from the cutoff state to a distribution is about 0.2 ms for the point models and about 2 ms for the uncertainty mixtures and the hybrid. Tilt at the early cutoff costs about 11 ms because the exit condition is integrated numerically. None of these times is the interesting constraint. The constraint is how early the distribution becomes informative.

The sequence net does not improve as the training set grows from 20 to 160 spins. Pre-drop log loss is 3.58, 3.83, 3.91, and 3.72. The last of those is worse than uniform, and the top-three rate at 160 spins is 0. The hybrid, which only sees the drag impact, stays near chance as well.

## 8. Quadrants

The quadrant tables are in the notebook under each cutoff. On these 20 test spins, 8 settled in quadrant 0, so the uniform row, which always names that quadrant, has a realised hit rate of 0.40 and a profit of +0.44 per unit. The bootstrap interval on that profit is [−0.28, +1.16]. A method has to be read against this realised baseline and against the sector log loss, not against 1/4 alone.

At the early cutoff no quadrant model beats that realised hit rate. The sequence net's sector log loss is 1.35, a small dip under 1.39, and its hit rate is 0.35. The physics quadrant kernels are nearly flat: the level and drag concentrations sit on the floor of the fit at the early cutoff.

At mid-spin the level model on the true angles reaches a hit rate of 0.45 and a sector log loss of 1.33. Its profit interval, [−0.02, +1.56], overlaps the uniform interval. The tracked level and drag models hit 0.35. That is not a clear quadrant prediction.

At pre-drop the deflector quadrant model is the result that separates:

| | hit | profit / unit | log loss |
| --- | --- | --- | --- |
| uniform | 0.40 | +0.44 | 1.386 |
| frequency | 0.40 | +0.44 | 1.376 |
| level | 0.25 | −0.03 | 1.393 |
| drag | 0.25 | −0.02 | 1.392 |
| deflectors | 0.75 | +1.92 | 0.796 |
| tilt | 0.75 | +1.92 | 0.796 |
| learned | 0.10 | −0.63 | 1.383 |
| hybrid | 0.55 | +1.10 | 1.087 |

The deflector profit interval is [+1.14, +2.56]. Mean probability on the true quadrant is 0.52, against 0.25 for uniform. Tilt matches the untilted deflector scores. The hybrid, which sees the drag impact angle and not the diamond landing, reaches a hit rate of 0.55, profit +1.10 per unit with interval [+0.33, +1.87], and log loss 1.09. The drag quadrant kernel itself stays at hit rate 0.25 and log loss 1.39. The 4-way sequence net hits 0.10. As with the pockets, the quadrant is readable in the last quarter-second, and the model that lands on a diamond is the one that reads it.

## 9. Frame rate

The same pre-drop test, with the tracked series kept at every first, second, or fourth frame:

| model | 60 fps | 30 fps | 15 fps |
| --- | --- | --- | --- |
| level, distance | 9.80 | 10.35 | 10.50 |
| drag, distance | 8.15 | 8.45 | 7.95 |
| deflectors, distance | 2.95 | 3.85 | 5.55 |
| deflectors, top-3 | 0.40 | 0.35 | 0.25 |
| deflectors, log loss | 2.863 | 3.119 | 3.559 |

Straight-up profit for the deflector model stays at +4.40 at all three rates, because the same three winning spins still hit. That column hides the degradation. At 15 fps the log loss is back next to the uniform value, while the mean error has grown from 3 pockets to 5.5, which is still shorter than a blind guess. Level and drag stay near 8–10 pockets at every rate. A bump in the drag straight-up number at 15 fps (+2.60, top-three 0.20, log loss 3.59) is the same kind of single-hit noise as the uniform row.

## 10. Humans

The protocol is `notebook/human-protocol.md`. A volunteer would see the same test clips, paused at the same cutoff, with no practice spins and no money, and would write a ranked top three. Skill is self-reported: amateur, intermediate, or advanced. Sheets are scored by `python -m roulette_pred.eval.humans` with the same points and the same two bets. The scorer was checked on a temporary sheet. No volunteer has filled one in, and this draft contains no human score.

## 11. What this does not show

It does not show that a casino wheel can be predicted from a phone or from a stream. The only measured video was rendered by the same program that defines the truth, and the one real still we tried failed the overlay check. It does not show a betting edge: the straight-up interval on 20 spins includes a total loss, and the house edge is not the quantity being estimated. It does not show that a neural net on angles fails in general. It shows that this net, on 160 noisy copies of one synthetic wheel, did not learn the diamond landing that the deflector rule uses directly. It does not show anything about people who watch roulette. The quadrant hit rate of 0.75 is the same synthetic 20 spins, and the uniform quadrant row on that sample is already 0.40 because quadrant 0 came up eight times.

The positive statement the numbers support is narrower. On this wheel, with this camera, the pocket is not determined by the rim motion a few seconds ahead. It is largely determined by which diamond the ball reaches, and that identity is only stable in the last fraction of a second. A scatter kernel around a continuous impact angle cannot stand in for that discrete choice. Downsampling from 60 to 15 frames per second keeps some of the localisation and spends the sharpness of the probabilities.

## 12. Next measurement

Replace `data/videos/session.mp4` with one public video of one European wheel and one fixed camera. Hand-label a few dozen spins with `label_cli`. Accept the tracker only when the overlay sits on the ball and on the green 0, which it does not yet do on the sample still. Refit the exit scale, the drag coefficients, and the diamond angles on the earlier spins, and score the later spins with the same contract. Recruit volunteers only after that table exists.
