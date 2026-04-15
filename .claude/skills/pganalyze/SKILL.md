---
name: pganalyze
description: Investigate Postgres performance via the pganalyze GraphQL API. Use when the user asks about slow queries, query runtime breakdowns, missing or unused indexes, index advisor suggestions, or active pganalyze issues/alerts. Wraps the `pga` CLI at the repo root.
---

# pganalyze investigations

The `pga` CLI (at the repo root as `pga.py`, runnable via `uv run pga.py ...` or `./pga.py` once `uv` is on PATH) wraps pganalyze's public GraphQL API. Use it to pull data from pganalyze without opening the UI.

## When to reach for this skill

Trigger on user asks like:
- "what are the slowest queries right now?" / "top queries in prod"
- "why is this query slow?" / "show me query <id>"
- "any missing indexes pganalyze is suggesting?" / "index advisor findings"
- "anything unused we can drop?"
- "what alerts / issues are open in pganalyze?"

## Prerequisites

- An API key. Create one at https://app.pganalyze.com. `PGANALYZE_API_KEY` env var, if set, overrides the config.
- For first-time setup, tell the user to run `pga setup` — it interactively captures API key, org slug, picks a default server from a listing, and takes a database ID. Individual pieces can be managed with `pga config set <key> <value>`, `pga config set-key`, `pga config clear-key`.
- Persist defaults so most commands need no arguments:
  - `pga config set organization_slug <slug>`
  - `pga config set server_id <humanId>`
  - `pga config set database_id <databaseId>`
- After that, most commands need no arguments. Confirm with `pga config show`.

## Always pass `--json` when using output programmatically

The CLI prints pretty tables by default. When you want to parse the output, read a single field, or feed it to the next step, add `--json` and pipe to `jq`.

## Playbook recipes

### 1. Triage slow queries
```
pga queries top --by pct-total --limit 10 --json
# pick the query id with highest pctOfTotal
pga queries show <query-id>
```
`pct-total` is usually the right sort first — it captures the "where is cumulative runtime going" answer. Then use `--by avg-time` to catch slow-but-infrequent offenders.

### 2. Review index advisor findings
```
pga indexes missing --json
pga indexes unused --json
```
Cross-reference by running `pga queries show <id>` on a slow query — related missing-index issues are attached under `relatedIssues`.

### 3. Sweep alerts / active issues
```
pga alerts list --json        # critical severity only
pga issues list --json        # all severities
pga issues show <issue-id>    # full description + references
```
**Acknowledging alerts is NOT supported** — pganalyze's public API doesn't expose the mutation. Point the user to the UI URL shown in `references[].url` if they need to ack.

## Interpreting `queries top` / `queries show` fields

| field | meaning | when it matters |
|---|---|---|
| `pctOfTotal` | % of total DB runtime consumed by this query | headline "where is time going" metric |
| `avgTime` | avg ms per call | slow individual executions |
| `totalCalls` | call count in the window | distinguishes hot-but-fast from slow-but-rare |
| `bufferHitRatio` | % served from shared buffers | low = going to disk, possible I/O bottleneck |
| `avgIoTime` | avg ms in I/O per call (needs `track_io_timing`) | confirms disk-bound queries |
| `statementTypes` | SELECT/UPDATE/... | sanity check when normalizedQuery is truncated |

## Limits & gotchas

- Default `getQueryStats` window is the last 24h. The CLI doesn't currently expose `--since`; if the user wants a different window, extend the CLI before answering.
- Rate limit guidance: "a few requests per hour". Don't loop or poll. Cache results within the conversation instead of re-fetching.
- Index/alert partitioning is a **client-side heuristic** on `id`/`description`/`references[].kind` (e.g. matches `index_advisor`, `missing_index`, `unused_index`). If the user reports a miss, inspect raw `pga issues list --json` and tune the heuristic in `pga.py` rather than working around it.
- Only `getServers`, `getIssues`, `getQueryStats` are in pganalyze's public API. Anything else is out of scope until they document it.

See `reference.md` in this directory for sample JSON shapes from each command.
