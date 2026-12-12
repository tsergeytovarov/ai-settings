---
name: agent-failure-audit
version: 1.0.0
description: |
  Use when the user asks to audit AI agent mistakes from their logs: "проверь
  ошибки агентов", "аудит ошибок", "что агенты делали не так за месяц", "стали
  ли агенты ошибаться реже", or for a scheduled monthly run. Scans Claude Code
  and Codex transcripts, labels the user's corrections by a stable failure
  taxonomy, reports rates per model, pattern and month, compares with the
  previous run and proposes countermeasures.
  SKIP: reviewing a single diff or PR (use code review), debugging one bug.
category: meta
---

# Purpose

Turn the user's corrections in agent transcripts into numbers that show which
failure patterns happen, on which models, and whether countermeasures work.

Read `taxonomy.md` before labeling. Codes must stay stable between runs.

# Process

1. **Pick the run directory.** Default `~/.agent-failures/runs/<YYYY-MM-DD>/`.
   It is outside any repo on purpose: transcripts contain colleagues' messages,
   client data and secrets. Find the previous run in `~/.agent-failures/runs/`;
   use its date as `--since` unless the user asked for a full history.
2. **Extract.**
   `python3 <skill>/scripts/extract.py --out <run> --since <date>`
   It writes candidate corrections and user-turn counts per model and month.
3. **Label every candidate.** Most candidates are not errors (often 50–70%).
   - Up to ~200 candidates: label yourself.
   - More: split `hits.jsonl` into chunks of ~200 and give each to a subagent
     (a cheaper model is fine) with the label list from `taxonomy.md`.
   - Output per chunk: `<run>/labels_<n>.jsonl`, one
     `{"id", "label", "note"}` per candidate; note ≤12 words, no secrets or names.
   - Check every id got a label before moving on.
4. **Report.**
   `python3 <skill>/scripts/report.py <run> --prev <previous run>`
   Read `<run>/report.md`.
5. **Interpret for the user**, briefly:
   - top patterns by rate and their change against the previous run;
   - model comparison only where the 95% intervals do not overlap; otherwise
     say the difference is noise;
   - for each top or rising pattern: what countermeasure exists now and which
     escalation step from `taxonomy.md` you propose.
6. **Propose, don't apply.** Rule, red-flag or hook changes go to the user as
   a proposal. Edit their settings only after a clear yes.

# Honest limits — state them in every report

- The rate counts how often the user corrected the agent, not how often it was
  wrong. Silent mistakes are invisible; tired users complain less.
- Models are confounded with tasks: if one model did long product sessions and
  another did documents, their rates compare tasks as much as models.
- Keyword extraction misses corrections phrased without the keywords.
- LLM labeling is noisy; spot-check 10–20 labels before trusting a trend.

# Anti-patterns

- Comparing raw error counts between models instead of rates per user turn.
- Calling a difference real when intervals overlap or a model has under 200 turns.
- Copying transcript text into a repo, a shared doc or a slide without anonymizing.
- Rewriting the taxonomy codes between runs: trends break.
