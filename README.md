# pga

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#install)
[![uv](https://img.shields.io/badge/run_with-uv-de5fe9.svg)](https://docs.astral.sh/uv/)

A tiny CLI over the [pganalyze GraphQL API](https://pganalyze.com/docs/api) for quick Postgres investigations: slow queries, index advisor findings, unused indexes, active issues/alerts.

Ships with a [Claude Code](https://claude.com/claude-code) skill in `.claude/skills/pganalyze/` that teaches Claude when and how to reach for this tool during DB-perf investigations.

> **Unofficial.** Not affiliated with pganalyze. Uses only their [documented public API](https://pganalyze.com/docs/api) (`getServers`, `getIssues`, `getQueryStats`).

## Install

Needs [`uv`](https://docs.astral.sh/uv/) (single-file script with inline deps):

```sh
brew install uv                      # or: curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then one-liner installs the `pga` CLI to `~/.local/bin/pga` and the Claude Code skill to `~/.claude/skills/pganalyze/` (available in every project):

```sh
curl -LsSf https://raw.githubusercontent.com/drewag/pg-analyze/main/install.sh | bash
```

Or from a local clone: `./install.sh`. Override locations with `PGA_BIN_DIR` / `PGA_SKILL_DIR`.

On first use, if no key is configured, `pga` will prompt for your pganalyze API key and save it to `~/.config/pga/config.toml` (chmod 600). You can also set it explicitly:

```sh
pga config set-key                   # prompts, stored in config
pga config clear-key                 # remove stored key
```

Precedence: `PGANALYZE_API_KEY` env var (if set) overrides the config file. Create a key at https://app.pganalyze.com.

## First-time setup

```sh
pga setup          # interactive: API key, org, default server (picked from a list), default db
pga config show    # review
```

Or set values individually:

```sh
pga config set organization_slug <slug>
pga config set server_id <humanId>
pga config set database_id <databaseId>
```

Config lives at `~/.config/pga/config.toml` (chmod 600, includes the API key once stored).

## Usage

```sh
pga queries top --by pct-total --limit 10      # top 10 by % of total runtime
pga queries top --by avg-time --limit 10       # top 10 by avg ms per call
pga queries show <query-id>                    # SQL + stats + related issues

pga indexes missing                            # index advisor: missing
pga indexes unused                             # index advisor: unused

pga issues list --severity critical            # all active issues
pga issues show <issue-id>

pga alerts list                                # critical issues
pga alerts show <alert-id>
```

Add `--json` to any command for machine-readable output.

## What's _not_ here

- **Alert acknowledgment.** pganalyze's public API exposes only one mutation (`addServer`). There's no documented way to acknowledge an issue/alert. Use the UI URL shown in `references[].url`.
- **Historical windows.** `queries top` uses pganalyze's default (last 24h). Extend the CLI if you need custom windows.
- **Anything beyond `getServers`, `getIssues`, `getQueryStats`.** Everything else pganalyze exposes is undocumented/private and can break without notice.

## Claude Code skill

The installer drops `SKILL.md` into `~/.claude/skills/pganalyze/` so it's auto-picked up by Claude Code in every project. Inside this repo it also lives at `.claude/skills/pganalyze/SKILL.md`. It documents trigger phrases, playbook recipes, and how to interpret the metrics.

## Contributing

Small PRs welcome — especially:
- New subcommands that stay within pganalyze's [documented public API](https://pganalyze.com/docs/api).
- Tuning the `_matches_kind` heuristic in `pga.py` for index/alert partitioning against real API responses.
- Additional Claude Code skill recipes.

Please keep the CLI to a single `pga.py` file (no build step).

## License

MIT — see [LICENSE](LICENSE).
