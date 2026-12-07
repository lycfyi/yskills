# Brief: fix the state-machine anomalies found by the TLA+ audit

## Background

Auditors read every status-writing path in the repos, modelled the
machines in TLA+, and ran TLC. Their reports are in
`<WORK>/out/<domain>.md`
(one file per domain).
Each report has: 1) machines, 2) anomalies with confidence and file:line,
3) TLA+ results, 4) fix direction. Specs and TLC logs: `<WORK>/specs/<domain>/`.
The audit read an earlier `origin/main`; your worktree is at the newest
`origin/main`, so line numbers may have moved a little.

## Your job

Fix the anomalies assigned to you (listed in your task), in your worktree(s) only.

1. Read the repo's own `CLAUDE.md` / `AGENTS.md` first and follow its rules (tests,
   lint, i18n, SQL style). Read the anomaly sections of the reports named in your task.
2. Re-verify each anomaly against the current code before you change anything. If the
   code already prevents it, or the auditor was wrong, do not change code; write
   "NOT A BUG: <line that prevents it>" in your result.
3. Check `<DECISION LOG PATH>` (newest first) when an anomaly touches a product rule. A recorded Human decision wins over the auditor.
   If a fix would change user-visible behaviour beyond "stop the bad state", do NOT do it;
   list it under "needs the Human" with one line on the choice.
4. Make the smallest fix that the `_Fixed` TLA+ model proves sufficient: status guard in
   the UPDATE's WHERE clause, check the rowcount and stop (no notification, no event
   row, return 409) when 0 rows matched, `SELECT … FOR UPDATE` / advisory lock inside the
   same transaction, move writes into one transaction, lease token on worker writebacks,
   stable idempotency key. Keep behaviour identical on the happy path.
   Do not refactor, rename, or reformat unrelated code.
5. DDL: this repo may NOT contain DDL unless it is `<migrations repo>`. Prefer code-only fixes. If a fix truly needs a new index,
   column or constraint, write the SQL into
   `<WORK>/ddl/<repo>-<short-name>.sql`
   (create the folder) with a header comment that says which anomaly it closes, and make
   the code safe both before and after the DDL is applied. Do not apply DDL anywhere.
6. Add or update unit tests where the repo has tests for that module (a test that would
   fail on the old code is best). Run the repo's typecheck/lint and the tests for the
   touched modules. Do not run a production build. Do not start dev servers.
   Do NOT connect to any database or call any external service.
   If `node_modules` is missing, run `pnpm install --frozen-lockfile --prefer-offline`
   (or the repo's documented install) inside your worktree only.
7. Commit in small commits by anomaly id (message: `fix(state): <id> <what>`; end with
   the repo's usual attribution trailer). Add only files you changed.
   Push with `git -C <absolute worktree path> push -u origin <branch name>`.
   Open ONE PR per worktree with `gh pr create` against `main`: title
   `fix(state): <area> state-machine fixes from TLA+ audit`; body
   in the user's language, plain words: one table "id | problem | fix | file"; a list of
   anomalies you did not fix and why; the DDL file if any (and "apply the DDL before
   merging"); test results.
   Never write internal paths (the decision log, `<WORK>`) into PR bodies or code comments;
   a short reason in a code comment is fine.
   Do NOT merge. Do NOT deploy. Do NOT apply DDL.
8. Do not start subagents. Do not touch any other worktree, and never `reset --hard`.

## Result file

Write `<WORK>/fix/<your-name>.md`
(create the folder) incrementally: per anomaly id → FIXED (commit sha, file:line) /
NOT A BUG (why) / NEEDS HUMAN (the one choice) / SKIPPED (why); the PR URL; DDL files;
test commands and their result. Final message to me: at most 30 lines, in the user's language, plain:
PR URL, counts per outcome, every NEEDS HUMAN item in one line each, any DDL.
