#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "click>=8.1",
#   "httpx>=0.27",
#   "rich>=13",
#   "tomli-w>=1.0",
# ]
# ///
"""pga — a small CLI over the pganalyze GraphQL API.

Docs: https://pganalyze.com/docs/api
Endpoint: https://app.pganalyze.com/graphql
Auth: `Authorization: Token <PGANALYZE_API_KEY>`
"""
from __future__ import annotations

import json
import os
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import click
import httpx
import tomli_w
from rich.console import Console
from rich.table import Table

ENDPOINT = "https://app.pganalyze.com/graphql"
CONFIG_PATH = Path(os.environ.get("PGA_CONFIG", Path.home() / ".config" / "pga" / "config.toml"))

console = Console()
err = Console(stderr=True)


# ---------- config ----------

def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("rb") as f:
        return tomllib.load(f)


def save_config(cfg: dict[str, Any]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CONFIG_PATH.open("wb") as f:
        tomli_w.dump(cfg, f)
    try:
        CONFIG_PATH.chmod(0o600)
    except OSError:
        pass


def get_api_key() -> str:
    """Return the pganalyze API key, prompting and persisting it if missing."""
    token = os.environ.get("PGANALYZE_API_KEY")
    if token:
        return token
    cfg = load_config()
    token = cfg.get("api_key")
    if token:
        return str(token)
    if not sys.stdin.isatty():
        err.print("[red]No pganalyze API key configured.[/red] Run `pga config set-key` interactively, or set PGANALYZE_API_KEY.")
        sys.exit(2)
    err.print("[yellow]No pganalyze API key on file.[/yellow] Create one at https://app.pganalyze.com (API Keys).")
    token = click.prompt("Paste API key", hide_input=True).strip()
    if not token:
        err.print("[red]empty key[/red]")
        sys.exit(2)
    cfg["api_key"] = token
    save_config(cfg)
    err.print(f"[green]saved to {CONFIG_PATH}[/green] (chmod 600)")
    return token


# ---------- graphql ----------

def gql(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    token = get_api_key()
    try:
        resp = httpx.post(
            ENDPOINT,
            headers={"Authorization": f"Token {token}", "Content-Type": "application/json"},
            json={"query": query, "variables": variables or {}},
            timeout=30.0,
        )
    except httpx.HTTPError as e:
        err.print(f"[red]HTTP error contacting pganalyze:[/red] {e}")
        sys.exit(1)
    if resp.status_code != 200:
        err.print(f"[red]pganalyze returned {resp.status_code}:[/red] {resp.text}")
        sys.exit(1)
    body = resp.json()
    if body.get("errors"):
        err.print("[red]GraphQL errors:[/red]")
        err.print_json(data=body["errors"])
        sys.exit(1)
    return body.get("data", {})


# ---------- helpers ----------

def resolve(kind: str, flag_value: str | None) -> str:
    """Resolve server_id / database_id / organization_slug from flag → env → config."""
    if flag_value:
        return flag_value
    env_map = {
        "server_id": "PGANALYZE_SERVER_ID",
        "database_id": "PGANALYZE_DATABASE_ID",
        "organization_slug": "PGANALYZE_ORG_SLUG",
    }
    env_val = os.environ.get(env_map.get(kind, ""))
    if env_val:
        return env_val
    cfg = load_config()
    val = cfg.get(kind)
    if val:
        return str(val)
    err.print(
        f"[red]Missing {kind}.[/red] Pass --{kind.replace('_', '-')}, "
        f"set {env_map.get(kind, '')}, or run `pga config set {kind} <value>`."
    )
    sys.exit(2)


def fmt_ts(ts: int | None) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def output(rows: list[dict[str, Any]] | dict[str, Any], columns: list[tuple[str, str]], as_json: bool, title: str | None = None) -> None:
    """Render rows as a rich table or JSON. columns = [(header, key), ...]."""
    if as_json:
        click.echo(json.dumps(rows, indent=2, default=str))
        return
    if isinstance(rows, dict):
        # single-record detail view
        table = Table(title=title, show_header=False, box=None)
        table.add_column("field", style="bold cyan")
        table.add_column("value")
        for header, key in columns:
            val = rows.get(key)
            table.add_row(header, _stringify(val))
        console.print(table)
        return
    table = Table(title=title)
    for header, _ in columns:
        table.add_column(header, overflow="fold")
    for row in rows:
        table.add_row(*[_stringify(row.get(k)) for _, k in columns])
    console.print(table)


def _stringify(val: Any) -> str:
    if val is None:
        return "—"
    if isinstance(val, float):
        return f"{val:.2f}"
    if isinstance(val, (list, dict)):
        return json.dumps(val, default=str)
    return str(val)


# ---------- cli root ----------

@click.group(help="pga — pganalyze GraphQL API CLI")
def cli() -> None:
    pass


# ---------- servers ----------

@cli.command(help="List servers (getServers).")
@click.option("--org", "organization_slug", help="Organization slug (or PGANALYZE_ORG_SLUG, or config).")
@click.option("--with-recent-data/--all", default=True, help="Only servers with data in last 24h.")
@click.option("--json", "as_json", is_flag=True, help="Output JSON.")
def servers(organization_slug: str | None, with_recent_data: bool, as_json: bool) -> None:
    org = resolve("organization_slug", organization_slug)
    data = gql(
        """
        query($slug: ID!, $recent: Boolean) {
          getServers(organizationSlug: $slug, withRecentData: $recent) {
            humanId name systemType systemScope systemId lastSnapshotAt
          }
        }
        """,
        {"slug": org, "recent": with_recent_data},
    )
    rows = data.get("getServers", []) or []
    for r in rows:
        r["lastSnapshot"] = fmt_ts(r.get("lastSnapshotAt"))
    output(
        rows,
        [("humanId", "humanId"), ("name", "name"), ("systemType", "systemType"), ("scope", "systemScope"), ("lastSnapshot", "lastSnapshot")],
        as_json,
        title=f"Servers in {org}",
    )


# ---------- config ----------

@cli.group(help="Read/write local defaults.")
def config() -> None:
    pass


@config.command("show")
def config_show() -> None:
    cfg = load_config()
    if not cfg:
        click.echo(f"(no config at {CONFIG_PATH})")
        return
    redacted = dict(cfg)
    if "api_key" in redacted:
        k = str(redacted["api_key"])
        redacted["api_key"] = f"{k[:4]}…{k[-4:]}" if len(k) > 8 else "***"
    click.echo(f"# {CONFIG_PATH}")
    click.echo(tomli_w.dumps(redacted).rstrip())


VALID_KEYS = {"organization_slug", "server_id", "database_id"}


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    if key not in VALID_KEYS:
        err.print(f"[red]unknown key[/red] — valid keys: {sorted(VALID_KEYS)} (use `pga config set-key` for api_key)")
        sys.exit(2)
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)
    click.echo(f"set {key}={value} in {CONFIG_PATH}")


@config.command("set-key", help="Prompt for and store the pganalyze API key in the config file.")
def config_set_key() -> None:
    token = click.prompt("Paste API key", hide_input=True).strip()
    if not token:
        err.print("[red]empty key[/red]")
        sys.exit(2)
    cfg = load_config()
    cfg["api_key"] = token
    save_config(cfg)
    click.echo(f"saved api_key to {CONFIG_PATH} (chmod 600)")


@config.command("clear-key", help="Remove the stored API key from the config file.")
def config_clear_key() -> None:
    cfg = load_config()
    if cfg.pop("api_key", None) is None:
        click.echo("no api_key in config")
        return
    save_config(cfg)
    click.echo(f"removed api_key from {CONFIG_PATH}")


# ---------- queries ----------

@cli.group(help="Query statistics (getQueryStats).")
def queries() -> None:
    pass


def _fetch_query_stats(database_id: str) -> list[dict[str, Any]]:
    data = gql(
        """
        query($db: ID!) {
          getQueryStats(databaseId: $db) {
            id queryUrl normalizedQuery truncatedQuery queryComment
            statementTypes totalCalls avgTime avgIoTime bufferHitRatio pctOfTotal
          }
        }
        """,
        {"db": database_id},
    )
    return data.get("getQueryStats", []) or []


@queries.command("top", help="Top queries by avg time or % of total runtime.")
@click.option("--by", "sort_by", type=click.Choice(["avg-time", "pct-total", "calls"]), default="pct-total")
@click.option("--limit", default=20, show_default=True)
@click.option("--database-id", help="Database ID (or PGANALYZE_DATABASE_ID, or config).")
@click.option("--json", "as_json", is_flag=True)
def queries_top(sort_by: str, limit: int, database_id: str | None, as_json: bool) -> None:
    db = resolve("database_id", database_id)
    rows = _fetch_query_stats(db)
    key = {"avg-time": "avgTime", "pct-total": "pctOfTotal", "calls": "totalCalls"}[sort_by]
    rows.sort(key=lambda r: r.get(key) or 0.0, reverse=True)
    rows = rows[:limit]
    output(
        rows,
        [
            ("id", "id"),
            ("pct%", "pctOfTotal"),
            ("avg ms", "avgTime"),
            ("calls", "totalCalls"),
            ("buf hit%", "bufferHitRatio"),
            ("query", "truncatedQuery"),
        ],
        as_json,
        title=f"Top {len(rows)} queries by {sort_by}",
    )


@queries.command("show", help="Full details for one query, including related issues.")
@click.argument("query_id")
@click.option("--database-id", help="Database ID override.")
@click.option("--server-id", help="Server ID override (for issue lookup).")
@click.option("--json", "as_json", is_flag=True)
def queries_show(query_id: str, database_id: str | None, server_id: str | None, as_json: bool) -> None:
    db = resolve("database_id", database_id)
    rows = _fetch_query_stats(db)
    match = next((r for r in rows if str(r.get("id")) == str(query_id)), None)
    if not match:
        err.print(f"[red]query {query_id} not found in recent stats for database {db}[/red]")
        sys.exit(1)

    # enrichment: any active issues referencing this query
    srv = server_id or load_config().get("server_id") or os.environ.get("PGANALYZE_SERVER_ID")
    related: list[dict[str, Any]] = []
    if srv:
        issues = _fetch_issues(server_id=str(srv))
        qurl = match.get("queryUrl") or ""
        for iss in issues:
            for ref in iss.get("references", []) or []:
                if ref.get("url") and qurl and ref["url"].rstrip("/") == qurl.rstrip("/"):
                    related.append(iss)
                    break
                if str(ref.get("name", "")) == str(query_id):
                    related.append(iss)
                    break
    match["relatedIssues"] = related

    if as_json:
        click.echo(json.dumps(match, indent=2, default=str))
        return

    output(
        match,
        [
            ("id", "id"),
            ("url", "queryUrl"),
            ("statement types", "statementTypes"),
            ("total calls", "totalCalls"),
            ("avg time (ms)", "avgTime"),
            ("avg io time (ms)", "avgIoTime"),
            ("buffer hit ratio", "bufferHitRatio"),
            ("% of total runtime", "pctOfTotal"),
            ("comment", "queryComment"),
        ],
        as_json=False,
        title=f"Query {query_id}",
    )
    console.rule("Normalized SQL")
    console.print(match.get("normalizedQuery") or "—")
    if related:
        console.rule(f"Related issues ({len(related)})")
        output(
            related,
            [("id", "id"), ("severity", "severity"), ("description", "description")],
            as_json=False,
        )


# ---------- issues / indexes / alerts (all via getIssues) ----------

def _fetch_issues(server_id: str | None = None, database_id: str | None = None, severity: list[str] | None = None) -> list[dict[str, Any]]:
    variables: dict[str, Any] = {}
    args: list[str] = []
    params: list[str] = []
    if server_id:
        variables["serverId"] = server_id
        params.append("$serverId: ID")
        args.append("serverId: $serverId")
    if database_id:
        variables["databaseId"] = database_id
        params.append("$databaseId: ID")
        args.append("databaseId: $databaseId")
    if severity:
        variables["severity"] = severity
        params.append("$severity: [String!]")
        args.append("severity: $severity")
    query = f"""
        query({', '.join(params)}) {{
          getIssues({', '.join(args)}) {{
            id databaseId description severity
            references {{ kind name url queryText }}
          }}
        }}
    """
    return gql(query, variables).get("getIssues", []) or []


def _pick_scope(server_id: str | None, database_id: str | None) -> tuple[str | None, str | None]:
    """Return (server_id, database_id). Explicit flags win; else fall back to configured server_id."""
    if server_id or database_id:
        return server_id, database_id
    return resolve("server_id", None), None


def _matches_kind(issue: dict[str, Any], needles: list[str]) -> bool:
    hay = " ".join(
        [
            str(issue.get("id", "")),
            str(issue.get("description", "")),
            " ".join(
                str(r.get("kind", "")) + " " + str(r.get("name", ""))
                for r in (issue.get("references") or [])
            ),
        ]
    ).lower()
    return any(n in hay for n in needles)


@cli.group(help="Index advisor findings (subset of getIssues).")
def indexes() -> None:
    pass


@indexes.command("missing", help="Missing-index / index-advisor suggestions.")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--json", "as_json", is_flag=True)
def indexes_missing(server_id: str | None, database_id: str | None, as_json: bool) -> None:
    srv, db = _pick_scope(server_id, database_id)
    issues = _fetch_issues(server_id=srv, database_id=db)
    matches = [i for i in issues if _matches_kind(i, ["index_advisor", "missing_index", "missing index"])]
    _render_issues(matches, as_json, title="Missing index suggestions")


@indexes.command("unused", help="Unused index findings.")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--json", "as_json", is_flag=True)
def indexes_unused(server_id: str | None, database_id: str | None, as_json: bool) -> None:
    srv, db = _pick_scope(server_id, database_id)
    issues = _fetch_issues(server_id=srv, database_id=db)
    matches = [i for i in issues if _matches_kind(i, ["unused_index", "unused index"])]
    _render_issues(matches, as_json, title="Unused indexes")


@cli.group(help="Active check-up issues (getIssues).")
def issues() -> None:
    pass


@issues.command("list")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--severity", type=click.Choice(["info", "warning", "critical"]), multiple=True)
@click.option("--json", "as_json", is_flag=True)
def issues_list(server_id: str | None, database_id: str | None, severity: tuple[str, ...], as_json: bool) -> None:
    srv, db = _pick_scope(server_id, database_id)
    rows = _fetch_issues(server_id=srv, database_id=db, severity=list(severity) or None)
    _render_issues(rows, as_json, title="Active issues")


@issues.command("show")
@click.argument("issue_id")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--json", "as_json", is_flag=True)
def issues_show(issue_id: str, server_id: str | None, database_id: str | None, as_json: bool) -> None:
    srv, db = _pick_scope(server_id, database_id)
    rows = _fetch_issues(server_id=srv, database_id=db)
    match = next((r for r in rows if str(r.get("id")) == str(issue_id)), None)
    if not match:
        err.print(f"[red]issue {issue_id} not found in active issues[/red]")
        sys.exit(1)
    if as_json:
        click.echo(json.dumps(match, indent=2, default=str))
        return
    output(
        match,
        [("id", "id"), ("severity", "severity"), ("database", "databaseId"), ("description", "description")],
        as_json=False,
        title=f"Issue {issue_id}",
    )
    refs = match.get("references") or []
    if refs:
        console.rule("References")
        output(refs, [("kind", "kind"), ("name", "name"), ("url", "url"), ("queryText", "queryText")], as_json=False)


@cli.group(help="Alerts (critical issues via getIssues). Acknowledge is not in the public API.")
def alerts() -> None:
    pass


@alerts.command("list")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--json", "as_json", is_flag=True)
def alerts_list(server_id: str | None, database_id: str | None, as_json: bool) -> None:
    srv, db = _pick_scope(server_id, database_id)
    rows = _fetch_issues(server_id=srv, database_id=db, severity=["critical"])
    _render_issues(rows, as_json, title="Critical alerts")


@alerts.command("show")
@click.argument("alert_id")
@click.option("--server-id")
@click.option("--database-id")
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def alerts_show(ctx: click.Context, alert_id: str, server_id: str | None, database_id: str | None, as_json: bool) -> None:
    # same shape as issues show — delegate
    ctx.invoke(issues_show, issue_id=alert_id, server_id=server_id, database_id=database_id, as_json=as_json)


def _render_issues(rows: list[dict[str, Any]], as_json: bool, title: str) -> None:
    for r in rows:
        refs = r.get("references") or []
        r["refNames"] = ", ".join(str(x.get("name", "")) for x in refs if x.get("name"))
    output(
        rows,
        [("id", "id"), ("severity", "severity"), ("description", "description"), ("refs", "refNames")],
        as_json,
        title=title,
    )


@cli.command(help="Interactive first-time setup: API key + default org, server, database.")
def setup() -> None:
    cfg = load_config()
    console.rule("pga setup")

    # 1. API key
    existing_key = cfg.get("api_key") or os.environ.get("PGANALYZE_API_KEY")
    if existing_key:
        masked = f"{existing_key[:4]}…{existing_key[-4:]}" if len(existing_key) > 8 else "***"
        source = "env" if os.environ.get("PGANALYZE_API_KEY") else "config"
        if click.confirm(f"API key already set ({masked}, from {source}). Replace?", default=False):
            existing_key = None
    if not existing_key:
        console.print("Create a key at https://app.pganalyze.com (API Keys).")
        token = click.prompt("Paste API key (leave blank to skip)", hide_input=True, default="", show_default=False).strip()
        if token:
            cfg["api_key"] = token
            save_config(cfg)
            console.print(f"[green]✓ saved api_key[/green] to {CONFIG_PATH}")
        else:
            console.print("[yellow]skipped — you'll be prompted on first API call[/yellow]")

    # 2. Organization slug
    console.rule("Organization")
    console.print(
        "pganalyze's public API doesn't expose an org listing. Find your slug in the UI URL:\n"
        "  app.pganalyze.com/organizations/[cyan]<slug>[/cyan]/…\n"
        "or on the org settings page (Organization → Settings)."
    )
    current_org = cfg.get("organization_slug")
    prompt_msg = f"Organization slug [{current_org}]" if current_org else "Organization slug (leave blank to skip)"
    org = click.prompt(prompt_msg, default=current_org or "", show_default=False).strip()
    if org and org != current_org:
        cfg["organization_slug"] = org
        save_config(cfg)
        console.print(f"[green]✓ organization_slug = {org}[/green]")

    # 3. Default server
    if org and (cfg.get("api_key") or os.environ.get("PGANALYZE_API_KEY")):
        console.rule("Default server")
        try:
            data = gql(
                """
                query($slug: ID!) {
                  getServers(organizationSlug: $slug, withRecentData: true) {
                    humanId name systemType lastSnapshotAt
                  }
                }
                """,
                {"slug": org},
            )
            servers_list = data.get("getServers") or []
        except SystemExit:
            servers_list = []
            console.print("[yellow]couldn't fetch servers — skipping[/yellow]")

        if not servers_list:
            console.print("[yellow]no servers with recent data returned[/yellow]")
        else:
            table = Table(show_header=True)
            table.add_column("#", style="bold")
            table.add_column("humanId")
            table.add_column("name")
            table.add_column("type")
            table.add_column("last snapshot")
            for i, s in enumerate(servers_list, 1):
                table.add_row(str(i), s.get("humanId", "—"), s.get("name", "—"), s.get("systemType", "—"), fmt_ts(s.get("lastSnapshotAt")))
            console.print(table)
            current_srv = cfg.get("server_id")
            default_idx = next((str(i + 1) for i, s in enumerate(servers_list) if s.get("humanId") == current_srv), "")
            choice = click.prompt(
                f"Pick a number to set as default server (blank to skip{f', current: {current_srv}' if current_srv else ''})",
                default="",
                show_default=False,
            ).strip()
            if choice:
                try:
                    picked = servers_list[int(choice) - 1]
                    cfg["server_id"] = picked["humanId"]
                    save_config(cfg)
                    console.print(f"[green]✓ server_id = {picked['humanId']} ({picked.get('name')})[/green]")
                except (ValueError, IndexError):
                    console.print("[yellow]invalid selection — skipped[/yellow]")
    else:
        console.print("[dim]skipping server selection (need org slug + API key)[/dim]")

    # 4. Default database id (no public endpoint to enumerate — free text)
    console.rule("Default database")
    console.print("Find the database ID in the pganalyze UI URL, e.g. app.pganalyze.com/databases/[cyan]<id>[/cyan]/…")
    current_db = cfg.get("database_id")
    db = click.prompt(
        f"Database ID (blank to skip{f', current: {current_db}' if current_db else ''})",
        default=current_db or "",
        show_default=False,
    ).strip()
    if db and db != current_db:
        cfg["database_id"] = db
        save_config(cfg)
        console.print(f"[green]✓ database_id = {db}[/green]")

    console.rule("Done")
    console.print("Run `pga config show` to review. Try `pga queries top` to verify.")


if __name__ == "__main__":
    cli()
