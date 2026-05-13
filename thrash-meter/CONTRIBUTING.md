# Contributing

Thanks for taking a look.

## Running tests

No dependencies, no virtualenv. Python 3.10+.

```sh
python3 tests/test_thrash_meter.py
```

## Testing locally in Claude Code

From a clone of this repo:

```text
/plugin marketplace add /absolute/path/to/thrash-meter
/plugin install thrash-meter@thrash-meter
```

The Stop hook will fire on every assistant turn in that session. Trigger
a few `Edit`/`Write` calls and watch the gauge in stderr.

## Adding a new marker

1. Edit `MARKERS` in `plugins/thrash-meter/hooks/thrash_meter.py`. Pick a
   weight (3 = strong correction, 2 = clear correction, 1 = mild).
2. Add or extend a fixture under `tests/fixtures/` that exercises it.
3. Add a test in `tests/test_thrash_meter.py`.
4. Run the suite.

Heavier markers run first and blank out their matches, so `actually,`
won't double-count as bare `actually`. Keep the order weight-desc.

## Style

- Stdlib only. No runtime dependencies.
- **Fail open.** Any exception in the hook should silently `exit 0`.
  Breaking a user's session over a bug in this hook is unacceptable.
- Keep the passive gauge under one line. It runs every turn.
- The breaker message goes to stderr (where Claude can see it on the
  next turn). Be specific and instructional, not chatty.
