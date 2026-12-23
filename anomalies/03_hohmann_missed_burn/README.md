# Anomaly 03: Mars Hohmann Transfer Missed Burn

## Incident Report
Our interplanetary flight planner computed an Earth-to-Mars Hohmann transfer,
but the transfer ellipse misses Mars's orbit completely!

## Your Mission
Open `anomalies/03_hohmann_missed_burn/mission.py` and inspect `plan_hohmann_burns(r1, r2, mu)`:
- Remember the transfer ellipse semi-major axis is $a_t = (r_1 + r_2) / 2$.
- Remember the vis-viva equation is $v = \sqrt{\mu (2/r - 1/a_t)}$ (NOT $1/r - 1/a_t$!).
- Burn 1 accelerates from $v_{c1}$ to $v_{t1}$; Burn 2 accelerates from $v_{t2}$ to $v_{c2}$.

Verify with:
```sh
./space-lab check 3
```
