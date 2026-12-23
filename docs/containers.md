# Container ships, inferred from where they dock

Written from `python -m tenknots.containers` and a hand check. A cargo ship (codes 70-79) is called a container
ship if it sat inside a box around Norfolk International Terminals or Virginia International Gateway
(`data_ref/container_terminals.csv`, with sources) under 0.5 knots for at least 2 hours in one stay, October 1, 2025
to May 31, 2026. Positions only, no outcome.

**425 cargo ships** got the label (their MMSIs stay out of the repo; `python -m tenknots.containers` rebuilds the list).

**Hand check:** 30 labelled ships drawn at random (seed 7), checked by name. 24 carry the name of a container
line or a known container fleet. 6 have names that don't identify a line, so they could not be
confirmed either way; none was clearly not a container ship. Names are not published.

**24 of 30 is below the 27 the plan requires, so results for this group are exploratory.**
