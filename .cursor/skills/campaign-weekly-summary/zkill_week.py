#!/usr/bin/env python3
"""Kills and losses for one side of a campaign, per day, from zKillboard.

zKillboard is the source of truth for a campaign's weekly ISK: the site's
campaign killmail table only scores mails in campaign systems and misses
mails its stream and ESI ingest never saw (see SKILL.md).

    python3 -I zkill_week.py --region 10000047 \
        --ours 99011978 99013187 --since 2026-11-30 --until 2026-12-06 \
        --cache /path/to/scratch/zk.json

A mail is a loss when the victim's alliance is in --ours, and a kill when
it isn't and any attacker's alliance is. Mails with no --ours alliance on
either side are left out. Days are UTC (EVE time), both ends inclusive.

zKillboard serves at most the last 7 days with pastSeconds, so run it
within a week of --since. Standard library only.
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import sys
import time
import urllib.request
from pathlib import Path

API = (
    "https://zkillboard.com/api/kills/regionID/{region}"
    "/pastSeconds/{seconds}/page/{page}/"
)
USER_AGENT = "campaign-weekly-summary"
MAX_SECONDS = 604800  # zKillboard's limit for pastSeconds.
MAX_PAGES = 50


def fetch_region(region: int) -> list[dict]:
    mails: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        url = API.format(region=region, seconds=MAX_SECONDS, page=page)
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        if not data:
            break
        mails.extend(data)
        print(f"region {region} page {page}: {len(data)}", file=sys.stderr)
        time.sleep(1.1)  # Be polite: zKillboard rate-limits bursts.
    return mails


def load(regions: list[int], cache: Path | None) -> list[dict]:
    if cache and cache.exists():
        return json.loads(cache.read_text())
    mails: dict[int, dict] = {}
    for region in regions:
        for mail in fetch_region(region):
            mails[mail["killmail_id"]] = mail
    result = list(mails.values())
    if cache:
        cache.write_text(json.dumps(result))
    return result


def side_of(mail: dict, ours: set[int]) -> str | None:
    if mail["victim"].get("alliance_id") in ours:
        return "loss"
    if any(a.get("alliance_id") in ours for a in mail["attackers"]):
        return "kill"
    return None


def summarise(mails, ours: set[int], since: str, until: str) -> dict:
    days = collections.defaultdict(
        lambda: {
            "kills": 0,
            "isk_destroyed": 0.0,
            "losses": 0,
            "isk_lost": 0.0,
        }
    )
    systems = collections.Counter()
    for mail in mails:
        day = mail["killmail_time"][:10]
        if not since <= day <= until:
            continue
        side = side_of(mail, ours)
        if side is None:
            continue
        value = (mail.get("zkb") or {}).get("totalValue", 0.0)
        row = days[day]
        if side == "kill":
            row["kills"] += 1
            row["isk_destroyed"] += value
        else:
            row["losses"] += 1
            row["isk_lost"] += value
        systems[mail["solar_system_id"]] += 1
    total = {"kills": 0, "isk_destroyed": 0.0, "losses": 0, "isk_lost": 0.0}
    for row in days.values():
        for key in total:
            total[key] += row[key]
    return {
        "days": dict(sorted(days.items())),
        "total": total,
        "busiest_systems": systems.most_common(5),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--region", type=int, nargs="+", required=True)
    parser.add_argument("--ours", type=int, nargs="+", required=True)
    parser.add_argument("--since", required=True, help="YYYY-MM-DD, UTC")
    parser.add_argument("--until", default=dt.date.today().isoformat())
    parser.add_argument("--cache", type=Path, help="JSON file to reuse")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    mails = load(args.region, args.cache)
    summary = summarise(mails, set(args.ours), args.since, args.until)
    if args.json:
        print(json.dumps(summary, indent=2))
        return 0
    print("| Day | Kills | ISK destroyed | Losses | ISK lost |")
    print("| --- | --- | --- | --- | --- |")
    rows = list(summary["days"].items()) + [("**Week**", summary["total"])]
    for day, row in rows:
        print(
            f"| {day} | {row['kills']} | {row['isk_destroyed'] / 1e9:.2f}B"
            f" | {row['losses']} | {row['isk_lost'] / 1e9:.2f}B |"
        )
    print(
        "\nBusiest systems (solar_system_id, mails):",
        summary["busiest_systems"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
