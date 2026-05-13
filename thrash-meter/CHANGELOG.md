# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-05-13

### Added
- Initial release.
- `Stop` hook that scores each assistant turn against a weighted list of
  self-correction markers.
- Phase inference based on whether the turn used `Edit`, `Write`,
  `MultiEdit`, or `NotebookEdit`.
- Passive ASCII gauge rendered to stderr on every turn.
- Circuit breaker that exits 2 with an instructional message back to
  Claude when implement-phase score crosses the configured threshold.
- Env-var configuration: `THRASH_BREAKER_THRESHOLD`, `THRASH_QUIET`,
  `THRASH_NO_COLOR`.
- Stdlib-only test suite with fixture transcripts.
- GitHub Actions CI matrix (Ubuntu + macOS × Python 3.10, 3.11, 3.12).
