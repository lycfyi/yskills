---
name: entropy
description: Reduce entropy in a codebase and in the text that steers its agents. Three modes. Code — one concept implemented several times, dead code, drifting copies across repos → one implementation, callers migrated, old ones deleted, a check that stops regrowth. Text — CLAUDE.md / AGENTS.md / skills / runbooks too long or unread → inventory, turn checkable rules into lints, hooks and tests, run a controlled experiment to decide what stays. State — implicit state machines spread across status columns and UPDATE statements → extract transition tables, model them in TLA+, let TLC find races, double execution and stuck states, then fix per repo in draft PRs. Plus a weekly gardener pass. Trigger on /entropy, "减熵", "降熵", "删重复实现", "CLAUDE.md 太长", "这些规则改成 lint", "隐式状态机", "会不会付两次", "reduce entropy", "dead code sweep", "our CLAUDE.md is too long", "turn these rules into lint", "implicit state machine", "TLA+ audit", "can this pay twice", "gardener". NOT for fixing a single bug, rewording one string, or only cleaning worktrees.
license: MIT
compatibility: Needs git and bash. The state mode needs Java 11+ and tla2tools.jar (TLC), read-only access to the database schema, and subagents. Draft PRs use the GitHub CLI `gh`.
---

# Entropy

Credits: the code mode follows @Khazix0918 (数字生命卡兹克)'s long `/goal` prompt for architecture
entropy reduction (https://x.com/Khazix0918/status/2126324185626734795). The gardener mode and "every correction becomes a check" come from
@poteto (Lauren Tan)'s samwise and pstack's `/correct` (https://github.com/cursor/plugins/tree/main/pstack).

Three ways a codebase gets harder to change without anyone deciding it should: the same idea
implemented in several places (code), instructions to agents that nobody can verify (text), and
lifecycles that exist only as scattered `UPDATE ... SET status =` statements (state). Each mode
below turns the mess into one source of truth plus a machine check that keeps it from growing back.

Pick the mode first. If several apply, do them in this order: **state, code, text** — state fixes
touch the very write paths a code pass would consolidate.

## Shared rules

- **Not authorized unless the user says so:** merging, deploying, DDL, changing production data,
  sending anything outside the repo, changing public APIs or user-facing copy. Everything lands as
  a draft PR with CI run.
- One worktree per repo, from `origin/main`, branch `<mode>/entropy-<date>`, at an **absolute**
  path (`git -C <repo> worktree add <relative>` resolves relative to the repo and nests the
  worktree inside it). Never edit the shared main checkout: another session may own its changes.
- **Delete, don't coexist.** Once callers are migrated, the old implementation goes. No
  compatibility shim.
- Keep two lists: what the user decided, and what the agent decided. Mark the second "not approved".
- Ask the user one decision at a time, as a multiple-choice question with the recommendation first.
- Say the scale before fanning out. Reference run: 7 audit + 5 fix subagents ≈ 3.7M tokens.
  If the user only cares about one domain, audit only that one.
- To see what a branch changed, use `git diff origin/main...HEAD` (three dots). Two dots also
  counts whatever main merged since, and you will "review" someone else's work.

Outputs go to: a decision record (or the repo's equivalent), draft PRs, and the state files each
mode names below. Next run starts by re-running the inventory and comparing against last time.

## Code mode

State files (pick a folder, e.g. `docs/architecture/entropy/`): `MAP.md` (scan results),
`TASK-POOL.md`, `PROGRESS.md`. When resuming, read the last two first.

1. **Scan.** Up to 5 read-only subagents over `origin/main`: several implementations of one
   concept, zero-reference files, circular imports, copies drifting between repos. Numbers in
   `MAP.md` are grep counts; re-verify each one right before acting on it.
2. **Split the pool.** Anything that changes money, metric definitions, runtime behaviour,
   removes a flag or env var, or is visible to users → a **D item**, waits for the user. The rest
   → **T items**, ranked by value, done directly.
3. **Done means**, per batch:
   1. exactly one canonical implementation;
   2. every caller migrated and the old implementation deleted;
   3. typecheck, lint and the relevant unit tests pass (no full build needed);
   4. a machine check against regression — lint rule, CI grep, or a test with a ceiling number;
      if impossible, say why;
   5. an independent subagent reviewed the diff (a second model from another vendor is better).
4. One commit per batch, progress in `PROGRESS.md`. Ship one at a time and check production after.
5. A change touching hundreds of files that other sessions are also editing (e.g. auth preamble
   in every route) → park it with the reason.

## Gardener (weekly)

Pull one kind of weed per week: the same class of problem that re-grew in last week's merged PRs.
Remove it and add a check so it can't grow back.

1. Collect last week's merged commits per repo. Skip any weed class whose gardener PR was closed
   unmerged — the user said no.
2. Pick **one** class, the most frequent: seen ≥2 times last week, or a new helper duplicating one
   that already exists. Only provable classes: hand-rolled code that should use the shared
   implementation, duplicates, unreferenced code, flags already at 100%, comments that contradict
   code, unreferenced files.
3. Report only, never fix: user-visible changes; money, metric or runtime-behaviour changes.
4. Fix, strongest first: consolidate into the shared implementation → types → lint (message names
   the file or function to use instead; grandfather existing hits with a suppressions file so only
   new ones fail) → test. No explanatory comments, no drive-by edits.
5. Prove the new check fires on the real code from last week's PR; paste the output in the PR body.
6. Verify with typecheck, lint and related tests. One draft PR: where the weed appeared, numbers
   before and after, the check's error on the old code.
7. If last week's gardener PR is still open, report only — don't stack a new one.
8. Report: first line `Gardener MM-DD`; second line the verdict (which weed, or why no PR); then
   the PR link, what it consolidated, the check, why this class; then at most 3 other weeds seen.

## State mode (implicit state machines + TLA+)

State files (e.g. `docs/architecture/state-machines/`): `README.md` (summary table, fix PRs, rerun
commands), one report per domain (transitions, anomalies, TLC results, fix), and
`specs/<domain>/` with `X.tla` (as the code is) and `X_Fixed.tla` (smallest fix). Keep the
scratch directory **outside `/tmp`** — a reboot or a usage-limit pause otherwise loses the run.

1. **Inventory** (main session):
   - Read-only DB query on `information_schema.columns` for columns named like status, state,
     stage, verdict, outcome, plus their CHECK constraints → `status_columns.tsv` (header row,
     schema in col 1, table in col 2) and `checks.tsv`. Reference run: 109 columns in 67 tables.
   - One read-only worktree per repo, `<repo>-worktrees/sm-audit`.
   - `scripts/state-writers-index.sh <WORK>` lists raw-SQL writers per table and repo. It misses
     ORM calls and SQL built from strings; treat it as a starting list.
2. **Extract and model.** Up to 7 subagents, one domain each, money first. Brief:
   [`references/state-audit-brief.md`](references/state-audit-brief.md) with `<WORK>` and the repo
   list filled in. It covers the four atomicity kinds, anomaly classes A–J (each CONFIRMED or
   PLAUSIBLE with a read-only SQL sketch), the modelling rules, and writing output incrementally.
3. **TLC.**
   - Always pass `-deadlock`. Without it, a model that finishes all requests and stops is reported
     as a deadlock.
   - Some `_Fixed` configs may still violate by design (the fix narrows, not removes, a window).
     Write that down in the report before running, or it reads as a failed fix.
4. **Fix.** Up to 5 subagents, one per repo, brief
   [`references/state-fix-brief.md`](references/state-fix-brief.md).
   - Twin repos (one ported from the other) go to the same agent, fixed together.
   - Two agents in one repo → split by file, separate worktrees.
   - Re-verify every anomaly against current code first. In the reference run 2 CONFIRMED
     anomalies had already been fixed by the time the fixer arrived.
   - Only fixes a `_Fixed` model proved sufficient: status guard in the WHERE, rowcount check
     (0 rows → 409, no notification), lock or single transaction, lease check on writeback,
     stable idempotency key.
   - DDL only in the repo that owns migrations; elsewhere write it to a file for the user.
   - Behaviour the user can see changes → "agent decided, not approved".
5. **Close.** Specs, reports and README go to the main branch of wherever you keep docs, with a
   decision record. PRs wait for the user. Before landing, check whether main touched the same
   files since.

**Extension: all implicit invariants.** When the user wants every invariant, not only state
machines: (a) inventory with 4 read-only agents (money; core workflow; people and messaging;
cross-domain schema and twin repos) — each invariant gets its source, what enforces it, one
counting SQL, a proof target and a test target; (b) prove inductive invariants with Apalache
(`--init=Init --length=0`, `--init=IndInv --length=1`, then IndInv ⇒ Inv; add `@type` annotations,
replace RECURSIVE with `ApaFoldSet`), arithmetic rules with Z3; if it won't prove, write "bounded
check only", never more; (c) run every counting SQL read-only on production, triage rows into
still-happening / legacy data / wrong SQL / allowed exception, and add property tests
(fast-check, hypothesis; PGlite for SQL guards) where reverting the fix must turn them red.
Check first whether another session is already adding property tests the same day.

Lessons from the reference run:
- A guard written as a CTE whose columns the final SELECT never reads is dropped by Postgres and
  never runs. Make the final SELECT depend on it.
- The writers index misses ORM calls; an auditor who trusts it misses transitions.

## Text mode

A correction the user gives an agent belongs here too: look it up in a rule-to-check table
(e.g. `docs/operations/RULE-CHECKS.md`, one row per rule: the rule, what enforces it). If the rule
is already there but nothing checks it, that is a repeat offence — upgrade it to a check in the
same change.

1. **Inventory.** Measure what is loaded on every turn first — the root CLAUDE.md / AGENTS.md and
   every skill's `description` — then the rest. Lines and tokens per file, sorted.
2. **Classify** (subagent): each statement is either *restates code or another doc* (delete),
   *machine-checkable* (turn into a check, then delete), or *needs judgment* (keep only if short).
   Also flag statements pointing at paths that no longer exist.
3. **Turn into code.** A lint in CI with its own test, a hook (`.claude/hooks/`, or global), or
   argument validation in the script it is about. Prove it fires on one real past mistake, then
   delete the text and add a row to the rule-to-check table.
4. **Pre-register the deletion rule** before any experiment, in `PREREGISTRATION.md`. Reference
   rule: median of 3 runs per task; keep the larger text only if it scores ≥2 points higher on at
   least one task and ≥2 lower on none. Scope in one sentence ("only text whose topic the task
   uses"); don't add a second scope rule — two scope rules contradicted each other last time.
5. **Run the control.** 1–2 real tasks from this repo whose conditions differ only in the text,
   3 runs per arm, from a commit with no history. Score with automatic probes plus a blind judge
   from another vendor. Audit which files each run opened and whether it read outside the sandbox.
6. Delete per the rule, write the decision record, open the PR.

Lessons from the reference run:
- Check what weekday a date in a probe falls on before scoring against it.
- A "zero skills" arm must also remove the Codex copy (`.agents/skills`).
- Permission deny rules also block reads through Bash; no separate sandbox needed, but verify
  with an audit of the transcripts.
- Hooks must let headless `claude -p` through (`CLAUDE_CODE_ENTRYPOINT=sdk-cli`) or scheduled
  jobs hang.
- Codex reads AGENTS.md, not `~/.claude/CLAUDE.md`. Before deleting a rule because it duplicates
  the global file, check where Codex would get it.
- Tasks that are too easy score full marks in every arm; probes need pressure.
