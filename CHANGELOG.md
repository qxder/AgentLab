# Changelog

## 0.3.0

- Added phase-specific action prompts, strict JSON decoding, bounded action correction, and retry usage in run traces.
- Added provider generation limits, top-p options, and Ollama reasoning controls.
- Diagnosed three saved Qwen3 runs and reproduced a matched three-task, three-strategy local pilot.
- Completed the matched Qwen3 4B and 8B Basic and holdout study, with 632 pairs across formal comparisons, ablations, and fault probes.
- Added an interactive Research page with archive-backed filters, paired confidence intervals, resource plots, real failure replay, and reproducibility downloads.

## 0.2.0

- Added a responsive React workbench with English and Simplified Chinese UI, theme preferences, and editable examples.
- Added live run traces, playback controls, three-strategy comparison, benchmark progress, and JSON/CSV exports.
- Added an independent browser Mock runtime built from the shared fixtures and suite, with Python/TypeScript parity tests for all 102 combinations.
- Added same-origin full mode, provider discovery, per-run tool selection, background benchmark jobs, and history controls.
- Added browser interaction tests, a manual GitHub Pages workflow, and actual demo screenshots and a recording guide.

## 0.1.0

- Implemented a bounded Python agent loop with Direct Answer, Tool Calling, and Plan-and-Execute strategies.
- Added a deterministic Mock provider, a Chat Completions adapter, and a loopback model adapter.
- Registered five read-only tools and added action validation, timeout, cancellation, and budget handling.
- Added redacted traces, SQLite persistence, JSON and JSONL exports, and a CLI.
- Added the original 34-case basic suite, strategy comparisons, and evaluation reports.
- Added a local FastAPI service, pytest coverage, CI configuration, and bilingual documentation.
- Recorded Mock simulation and local API results for the original release. The local Qwen3 experiments were completed in 0.3.0.
