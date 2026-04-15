# pganalyze CLI reference

Quick command cheatsheet and representative JSON shapes. Shapes come from the [pganalyze API docs](https://pganalyze.com/docs/api) — real responses may include `null` fields and may add new fields.

## Command map

| command | wraps | notes |
|---|---|---|
| `pga servers` | `getServers` | needs `organization_slug` |
| `pga queries top --by {avg-time,pct-total,calls}` | `getQueryStats` | client-side sort & limit |
| `pga queries show <id>` | `getQueryStats` + `getIssues` | enriches with related issues |
| `pga indexes missing` | `getIssues` (filtered) | matches `index_advisor` / `missing_index` |
| `pga indexes unused` | `getIssues` (filtered) | matches `unused_index` |
| `pga issues list [--severity ...]` | `getIssues` | all kinds |
| `pga issues show <id>` | `getIssues` | full detail + references |
| `pga alerts list` | `getIssues severity=critical` | acknowledge is not in public API |
| `pga alerts show <id>` | `getIssues` | alias of `issues show` |
| `pga config show` / `pga config set <key> <value>` | — | valid keys: `organization_slug`, `server_id`, `database_id` |

## Resolution order for scope

`--flag` > env var (`PGANALYZE_SERVER_ID`, `PGANALYZE_DATABASE_ID`, `PGANALYZE_ORG_SLUG`) > `~/.config/pga/config.toml`.

API key precedence: `PGANALYZE_API_KEY` env var > `api_key` in config file. If neither is set, `pga` prompts interactively on first use and saves to config (chmod 600). Manage with `pga config set-key` / `pga config clear-key`.

## Sample shapes

### `pga servers --json`
```json
[
  {
    "humanId": "bdp4m73ysjgefke7i2dgkenzi4",
    "name": "prod-primary",
    "systemType": "amazon_rds",
    "systemScope": "us-east-1",
    "systemId": "prod-primary",
    "lastSnapshotAt": 1744713600,
    "lastSnapshot": "2025-04-15 12:00 UTC"
  }
]
```

### `pga queries top --json`
```json
[
  {
    "id": 123456,
    "queryUrl": "https://app.pganalyze.com/databases/xyz/queries/123456",
    "normalizedQuery": "SELECT * FROM orders WHERE customer_id = $1",
    "truncatedQuery": "SELECT * FROM orders WHERE customer_id = $1",
    "queryComment": null,
    "statementTypes": ["SELECT"],
    "totalCalls": 184200,
    "avgTime": 42.7,
    "avgIoTime": 8.1,
    "bufferHitRatio": 98.2,
    "pctOfTotal": 12.4
  }
]
```

### `pga queries show <id> --json`
Same per-row fields as above, plus:
```json
{
  "relatedIssues": [
    {
      "id": "index_advisor_missing_index:orders:customer_id",
      "severity": "warning",
      "description": "Missing index on orders(customer_id)",
      "references": [
        {"kind": "index_advisor", "name": "orders.customer_id", "url": "https://app.pganalyze.com/...", "queryText": null}
      ]
    }
  ]
}
```

### `pga issues list --json` (shared by `indexes`, `alerts`, `issues show`)
```json
[
  {
    "id": "unused_index:orders:idx_orders_legacy",
    "databaseId": 42,
    "severity": "info",
    "description": "Index idx_orders_legacy has not been used in 30 days",
    "references": [
      {"kind": "index", "name": "idx_orders_legacy", "url": "https://app.pganalyze.com/...", "queryText": null}
    ]
  }
]
```

## Filtering heuristic (for index/alert buckets)

The public `getIssues` endpoint doesn't expose a typed "kind" filter, so the CLI matches substrings case-insensitively across `id`, `description`, and `references[].kind/name`:

- **missing indexes**: `index_advisor`, `missing_index`, `missing index`
- **unused indexes**: `unused_index`, `unused index`
- **alerts**: `severity=critical` passed to the API directly

If a real response doesn't match these substrings, update the needle lists in `pga.py` (`_matches_kind` calls).
