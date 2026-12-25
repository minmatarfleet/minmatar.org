# Tribe catalog report bindings

Town hall and member metrics are bound to **catalog entries** (`TribeGroup.code`), not display names or hardcoded SQL.

## Layers

| Layer | Role | Location |
|-------|------|----------|
| **Catalog** | Which groups exist | DB fixtures + `TribeGroup.code` |
| **Report bindings** | Which metrics apply, scope, source | `tribes/reports/registry.py` |
| **Report queries** | How to compute metrics | `tribes/reports/queries/` |
| **Presentation** | Top-N, CSV columns | Binding `presentation` + CLI/API |

Town hall slides use report queries (mining ledger, industry orders, freight program, fleet commanders).

## Usage

```bash
# Single group (CSV matches Drive mining export columns)
pipenv run python manage.py town_hall_report \
  --group supply.mining --view town_hall --period 30d --format csv

# All automated bindings
pipenv run python manage.py town_hall_report --all --view town_hall --period 30d --format json

# Read-only production data (no writes; requires DB_READONLY_* in backend/.env)
pipenv run python manage.py town_hall_report \
  --all --view town_hall --period 30d --database production_readonly
```

API: `GET /api/tribes/{tribe_id}/groups/{group_id}/reports/{view}?period=30d&scope=roster` (group chief / tribe chief auth). `scope` overrides the binding default (`roster` = tribe members, `alliance` = all linked pilots); only for reports that support both.

## Registry

Bindings are keyed by `TribeGroup.code` in `REPORT_BINDINGS`. Groups with nothing stored to measure yet (Tournaments, Fanfest, Recon, Diplomacy, Structures) set `manual=True`; their pages show coming soon. Capitals groups use qualifying ship types from group asset requirements.

The Mining group's Activity tab has its own month figures and doesn't read these bindings: see [the Mining leaderboard](../../../docs/tribes/mining-leaderboard.md).

## Archived runbooks

The one-off Industry + Market → Supply tribe merge (July 2026, `merge_supply_tribe`) is in [docs/archive/runbooks/supply-tribe-merge.md](../../../docs/archive/runbooks/supply-tribe-merge.md).
