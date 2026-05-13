# thrash-meter

A `Stop`-hook circuit breaker for Claude Code. Counts self-correction
markers (`actually`, `wait`, `hmm`, `scratch that`, …) in each assistant
turn, renders a passive gauge, and exits 2 to tell Claude to stop and
re-plan when thrash crosses threshold during implementation.

See the [project README](../../README.md) for the full hypothesis, the
threshold table, the marker list, configuration, and caveats.
