# Failure taxonomy

Built from about 850 candidate corrections in real Claude Code and Codex logs.
Each pattern lists how to spot it in a user's reply, why agents do it, and the
countermeasure. Keep codes stable: reports compare rates across runs by code.

## Labels

| Code | Pattern | User signals | Why agents do it | Countermeasure |
|---|---|---|---|---|
| F01 | Claimed done without checking where the user looks | «ничего не поменялось», «не работает», "still broken" | Agent verifies in its own environment: tests, curl 200, local server, DOM. Green checks feel like proof | Hard gate: "done" only after checking the user's environment, otherwise «Проверено / Не проверено» |
| F02 | Same bug back after a claimed fix | «опять», «снова», «до сих пор» | Fixes the symptom of one case, leaves no regression check; often changed the wrong artifact | On a repeat: confirm the artifact the user runs, reproduce the exact case, name the root cause before editing |
| F03 | Did something other than asked | «я не это просил», «не так», «зачем» | Fills an ambiguous request with the most familiar interpretation instead of asking | Restate the goal in one line before large work; ask when two readings lead to different results |
| F04 | Scope creep and side effects | «я не просил», «куда делось», «зачем ты выключил» | "Helpful" extra actions; "show me first" read as "do it" | Side effects outside the request are Ask First; never remove adjacent things; diagnose, don't disable |
| F05 | Broke what worked | «сломал», «раньше работало» | Broad edits without checking neighbouring screens and flows | Check adjacent behaviour after wide edits; visual check for UI |
| F06 | Fabricated or ignored given context | «откуда это», «у них не такой логотип», «я же писал выше» | Plausible filler for missing data; earlier context not re-read | Facts from a source or labeled «допущение»; re-read user context before calculating |
| F07 | Wrong environment | «у тебя же есть доступ», «мы не в проде», «база пустая» | One failed attempt becomes "no access"; default assumption taken as fact | Check config, profile, second access path; state the environment and how you know |
| F08 | Over-process | «почему ты каждый шаг спрашиваешь», «хватит ревьюить», «проверь сам» | Permission rules and review loops without a stop condition; shifts work back | Pre-authorize in-scope edits; at most one review round; do lookups yourself |
| F09 | Verbosity, wrong format | «короче», «слишком длинно» | Defaults to full coverage instead of the key point | Length budget in style rules; numbers into tables or charts |
| F10 | Other agent error | anything clearly wrong that fits none of the above | — | Review the notes; promote to a new code if it repeats |
| N | Not an agent error | task statements, pasted logs, the user's own mistake, taste iterations | — | — |

When F01 and F02 both fit, use F02. Label F* only when the reply clearly
signals the agent was wrong.

## Escalation ladder

A countermeasure gets stronger only when data shows the weaker one did not work.

1. **Rule** in AGENTS.md or a style file. Cheapest; the model reads it and often ignores it.
2. **Red flag**: a concrete thought → problem → instead row. Works better than a principle because it names the trigger.
3. **Skill or checklist step** inside the workflow where the failure happens.
4. **Hook**: a harness check that blocks the behaviour mechanically, e.g. a Stop hook that rejects a final answer saying "done" without a «Проверено» block.

Escalate a pattern one level when its rate did not drop over two runs after the countermeasure landed.
