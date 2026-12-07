# Brief: extract implicit state machines (read-only audit)

## Goal

<!-- Fill in: one line on the product, the repo list, <WORK>, <domain>, the migrations
     repo and the decision log path. Everything in angle brackets is a placeholder. -->

<PRODUCT: one line>. Several services share one PostgreSQL.
Entity lifecycles are not declared anywhere: they exist only as `status` columns plus
scattered `UPDATE` statements across several repositories. We will write TLA+ models of these
state machines and run the TLC model checker on them. Your job is the input for that:
for the tables in your domain, extract the state machine **exactly as the code on main
implements it today**, with evidence. Precision matters more than coverage claims.
A wrong transition in your table becomes a wrong model.

## Where the code is (READ-ONLY)

Worktrees at the latest `origin/main`, one per repo:

    <ROOT>/<repo>-worktrees/sm-audit

Repos: <one line per repo: what it is, stack, ORM or raw SQL; which repo owns ALL DDL
(migrations, triggers, partial unique indexes); which repos are twins, i.e. one ported
from the other, so their code drifts>.

Hard rules:
- Do NOT edit, create or delete anything inside those worktrees. Do NOT run `git checkout`,
  `git switch`, `npm/pnpm install`, builds or tests there. Read and grep only.
- Do NOT query any database and do NOT call any external service.
- Do NOT start subagents. Do the work yourself.
- You write only inside `<WORK>/out/<domain>.md`
  and `<WORK>/specs/<domain>/`.
- Your final message to me is short. It may say "rate limited" if that happens; then
  make sure your output file already holds everything you found so far (write it
  incrementally, section by section, not only at the end).

## Ground truth already collected (read these first)

- `<WORK>/status_columns.tsv` — every status-like column in prod.
- `<WORK>/checks.tsv` — every CHECK constraint on those columns (allowed values).
- `<WORK>/writers/<schema.table>.txt` — `git grep` hits for raw-SQL
  `UPDATE/INSERT INTO/DELETE FROM <schema.table>` per repo. This index is INCOMPLETE:
  it misses Prisma calls, query builders, helper functions and SQL assembled from
  variables. Use it as a starting list, then search more.
- `<WORK>/orm_models.tsv` (optional) — ORM model name per table, so you can grep ORM writes
  (e.g. Prisma `prisma.<model>.update/updateMany/upsert/create/delete`, also `tx.<model>...`).
- DDL: `<migrations repo>-worktrees/sm-audit/<migrations dir>/`. Grep it for
  `CREATE TRIGGER`, `CREATE UNIQUE INDEX ... WHERE`, `CHECK`, and function bodies on
  your tables: a trigger or partial unique index is part of the state machine.

## What to extract, per state machine

1. **Entity and column**, every state with its meaning in one line, initial state(s),
   terminal states (states with no outgoing transition in code).
2. **Transition table.** One row per code path that writes the column (INSERT counts:
   it is the creation transition). Columns:
   `id | from (the guard exactly as coded, or "ANY — no guard") | to | actor (end user /
   customer / admin / moderator / cron job / webhook / AI) | entry point (route
   or job name) | repo/file:line | atomicity | rowcount checked? | side effects`.
   - **atomicity** is the most important column. Say which of these it is:
     (a) one conditional UPDATE with the expected status in the WHERE clause;
     (b) SELECT … then UPDATE in the same transaction WITH `FOR UPDATE`/advisory lock;
     (c) SELECT … then UPDATE WITHOUT a lock (check-then-act; say if they are even in
         one transaction);
     (d) unconditional UPDATE (no status guard at all).
   - **side effects**: other tables written in the same transition, jobs enqueued,
     emails/notifications/pushes sent, money moved, external API calls; and whether
     they are inside or outside the DB transaction.
3. **Cross-entity invariants** the code relies on (for example "a payout in PAID implies
   every ledger entry linked to it is PAID"). Say where each is enforced, or that
   nothing enforces it.
4. **Time-driven transitions**: cron/scheduler jobs that move state (expiry, auto-accept,
   auto-restore, reapers). Give schedule and the guard.
5. **Twin implementations**: the same transition implemented in two repos
   (twin repos, two front ends writing the same table, web app vs job runner).
   Report every difference in guard or side effect.

## Anomaly candidates (the part that matters most)

List every concrete way the implemented machine can reach a bad state. For each one give:
the exact command sequence or interleaving (actor A does X at file:line, actor B does Y
at file:line, in what order), the resulting bad state, and why nothing stops it. Classes
to check deliberately:

- A. Unguarded transition: an UPDATE with no status guard that can move an entity out of
  a terminal state or skip a required step.
- B. Check-then-act race (TOCTOU) between two requests or between a request and a job.
- C. Lost update: two writers read the same row and both write.
- D. Non-atomic multi-table transition: a crash or error between two writes leaves two
  tables disagreeing (also: external call inside/outside the transaction, in the wrong order).
- E. Stuck state: a non-terminal state with no exit, or whose only exit depends on a job
  or webhook that can be lost, with no reaper.
- F. Double execution: a retry, double click, duplicate webhook or re-run job repeats a
  non-idempotent effect (double pay, double notify, double count).
- G. Twin drift: two repos implement the same transition with different guards.
- H. Timer vs human race: an expiry/auto job and a manual action both fire.
- I. Guard mismatch: the route/UI checks one set of states and the SQL allows another.
- J. Rowcount ignored: a conditional UPDATE matched 0 rows but the code continues as if it
  succeeded (sends the notification, returns success, writes the audit row).

For each candidate state **confidence**: `CONFIRMED` (you read every line involved and the
bad state follows), or `PLAUSIBLE` (say what you could not verify). Also give a one-line
read-only SQL sketch that would show whether prod already contains the bad state.
Do not pad the list: an anomaly that an existing guard, constraint, trigger or lock
already prevents is NOT a candidate — but do list it briefly under "Checked and safe" with
the line that makes it safe, so the model can assume it.

Intended behaviour is recorded in `<DECISION LOG PATH>` (newest first) and in code
comments. If a surprising transition
is a recorded decision, say so and cite it; it is then not an anomaly.

## Output

Write the full result as Markdown to your output file. Use exact `repo/path:line`
references (paths relative to the repo root). Quote the decisive SQL or code line
for every guard. If you could not trace something, write "NOT TRACED" and why.
Do not design fixes; one line per candidate on the smallest fix direction is enough.

Your final message to me: at most 60 lines — the list of machines you extracted (states +
count of transitions), then the anomaly candidates ranked by severity (money and
user-visible effects first), each with class letter, confidence and the file:line.


## Part 2: TLA+ model and TLC run (do this after the extraction)

For the machines in your domain that carry money or user-visible effects, write TLA+
specs in `specs/<domain>/` and run TLC on them. Model the code AS IT IS, not as intended.

- One module per closely coupled group of entities (for example Payout + LedgerEntry
  + ProviderAttempt + webhook). Keep constants small (2 users, 2 rows, 2 concurrent
  requests, 1 job) so TLC finishes in minutes.
- Model each request/job as a process whose steps are split exactly at the code's
  atomicity boundaries: a lock-free SELECT then UPDATE is TWO steps; a conditional UPDATE
  in one statement is ONE step; a DB transaction is one step only if it holds row locks
  or uses a single conditional statement. External calls (payment provider, email, third-party APIs) are
  separate steps that can fail, time out, or be retried. Webhooks can arrive twice, late,
  or out of order. Crash = a process stops between any two steps.
- Write the invariants the business needs as TLA+ INVARIANTs (money paid at most once;
  terminal states stay terminal; cross-table agreement; no double notification) and,
  where relevant, PROPERTIES for liveness (every PROCESSING payout eventually reaches a
  terminal state, under weak fairness for jobs).
- Run TLC with:
  `"${JAVA:-java}" -XX:+UseParallelGC -cp "${TLA2TOOLS:-tla2tools.jar}" tlc2.TLC -workers 4 -deadlock -config X.cfg X.tla`
  (cd into the spec dir first. Keep `-deadlock`: without it, a model whose requests all
  finish and stop is reported as a deadlock). Keep each run under ~5 minutes; shrink constants if not.
- For every violated invariant: paste the shortest counterexample trace (trimmed) into
  your output file, then map each step back to the code `repo/path:line`. A trace is
  only a finding if every step maps to real code. If a trace depends on a modelling
  shortcut, fix the model and rerun.
- Then add a "fixed" variant of the model (same module with the smallest fix: guard in
  WHERE, rowcount check, FOR UPDATE, unique index, idempotency key) and show TLC passes
  it. Name it `<Module>_Fixed.tla`. This tells us the fix direction is sufficient.

Final output file layout: 1) machines (states, transitions table) 2) anomalies with
confidence 3) TLA+ modules, invariants, TLC results (violated / passed, states explored)
4) fix direction per confirmed anomaly, each with the exact file:line to change.
