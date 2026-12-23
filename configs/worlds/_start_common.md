Start distributions (Q1, approved 12-16): `start.time` is a list of [lo, hi, weight] day-time windows in ticks; `start.rain` the
probability of rain. setup/world_start.py draws both from sha256(world, seed, task), so a seed fixes them. Vanilla
starts (time 0, clear) stay as the control.
