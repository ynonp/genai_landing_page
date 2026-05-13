# thrash-meter

A Claude Code plugin that watches each assistant turn for **self-correction
markers** — phrases like *"actually"*, *"wait"*, *"hmm"*, *"scratch that"*,
*"on second thought"*, *"turns out"* — and decides whether the turn was
healthy exploration or unhealthy thrash.

It runs as a `Stop` hook. On every turn it does two things:

1. Renders a passive ASCII gauge to stderr with the weighted score and the
   inferred phase.
2. If we're in the **implement** phase and the score crosses a threshold,
   exits 2 with a message back to Claude telling it to stop, summarize what
   it learned, and ask whether to revise the plan.

## The hypothesis

Phrases that mark the model updating its own prior mid-stream are common.

* In **planning**, this is exploration — fine.
* In **implementation**, it's the plan being re-derived line by line —
  usually a sign to stop and re-plan.

Phase is inferred from whether the turn used `Edit`, `Write`, `MultiEdit`,
or `NotebookEdit`.

## Install

```text
/plugin marketplace add <user>/thrash-meter
/plugin install thrash-meter@thrash-meter
```

Replace `<user>` with the GitHub owner of the repo.

## Thresholds

| Phase     | Score | Label      | Behavior                       |
|-----------|-------|------------|--------------------------------|
| plan      | 0–10  | EXPLORING  | passive gauge (green)          |
| plan      | 11–20 | WANDERING  | passive gauge (yellow)         |
| plan      | 21+   | LOST       | passive gauge (red)            |
| implement | 0–4   | STEADY     | passive gauge (green)          |
| implement | 5–10  | WOBBLING   | passive gauge (yellow)         |
| implement | 11+   | THRASHING  | passive gauge (red)            |

The **circuit breaker** fires only when `phase == implement` AND
`score >= THRASH_BREAKER_THRESHOLD` (default 10) AND the `stop_hook_active`
flag from the Stop event is false. When it fires the hook exits 2 and writes
this kind of message to stderr (visible to Claude on the next turn):

```text
thrash-meter: circuit breaker tripped.
Discovery markers fired heavily this turn (score=20, threshold=10, phase=implement).
Markers: scratch that×1, i was wrong×1, ...

Stop implementing. Before you continue:
  1. Summarize what you just learned that contradicts the plan you started this turn with.
  2. Ask the user whether to revise the plan, or to keep going.
  3. Do not edit any more files until you have an answer.
```

## Marker weights

| Weight | Markers                                                                        |
|--------|--------------------------------------------------------------------------------|
| 3      | `scratch that`, `i was wrong`, `on second thought`, `let me reconsider`        |
| 2      | `turns out`, `actually,` (with comma), `wait,`, `hmm,`                         |
| 1      | `oh,`, `actually` (bare word)                                                   |

All matches are case-insensitive with word boundaries. Heavier markers
consume their text first so `actually,` doesn't double-count as `actually`.

## Configuration

| Env var                       | Default | Effect                                           |
|-------------------------------|---------|--------------------------------------------------|
| `THRASH_BREAKER_THRESHOLD`    | `10`    | Implement-phase score at which the breaker fires |
| `THRASH_QUIET`                | unset   | If `1`, suppress the passive gauge output        |
| `THRASH_NO_COLOR`             | unset   | If `1`, omit ANSI color codes                    |

## Repo layout

```text
thrash-meter/
├── .claude-plugin/marketplace.json
├── plugins/thrash-meter/
│   ├── .claude-plugin/plugin.json
│   ├── hooks/
│   │   ├── hooks.json
│   │   └── thrash_meter.py
│   └── README.md
├── tests/
│   ├── fixtures/*.jsonl
│   └── test_thrash_meter.py
└── .github/workflows/tests.yml
```

## Running tests

No dependencies needed.

```sh
python3 tests/test_thrash_meter.py
```

## Caveats

- **Markers are heuristic.** "Actually" can appear in perfectly clear
  prose. Use the score as a smoke signal, not a verdict.
- **Phase inference is coarse.** Edit/Write/MultiEdit/NotebookEdit is a
  proxy for implementation; a turn that runs only Bash or MCP tools shows
  up as `plan`.
- **Per-turn, not cumulative.** Slow-burn thrash spread across many turns
  won't trip the breaker. The signal is single-turn churn.
- **English only.** The marker list and word boundaries assume English.

## License

MIT — see [LICENSE](LICENSE).
