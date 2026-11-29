"""Commands: preflight, pipeline, serve. None of these approve a proposal."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from .config import API_BASE, DB_PATH, SITE_BASE, token_configured
from .crm import CrmClient
from .pipeline import run
from .scrape import scrape_live


def preflight() -> int:
    facilities = scrape_live()
    directory = sum(1 for item in facilities if item.in_directory)
    print(f"website_facilities={len(facilities)} directory={directory} homepage_only={len(facilities) - directory}")
    print(f"site={SITE_BASE}")
    if not token_configured():
        print("crm=not_configured")
        print("Set CLIPBOARD_CRM_TOKEN in .env or the environment, then rerun preflight. No CRM call was made.")
        return 2
    client = CrmClient()
    accounts = client.list_accounts()
    contacts = client.list_contacts()
    sample = client.get_account(accounts[0]["account_id"])
    parents = [row for row in accounts if not (row.get("billing_street") or "").strip() and "bellhaven" in row["name"].lower()]
    print(f"crm_accounts={len(accounts)} contacts={len(contacts)} api={API_BASE}")
    print("bellhaven_parents=" + ",".join(f"{row['account_id']}:{row['name']}" for row in parents))
    print("account_fields=" + ",".join(sorted(sample.keys())))
    print("token=configured_not_printed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bellhaven CRM reconciliation")
    parser.add_argument("command", choices=["preflight", "pipeline", "serve", "report"])
    parser.add_argument("--db", default=str(DB_PATH))
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if args.command == "preflight":
        return preflight()
    if args.command == "pipeline":
        summary = run(db_path=args.db)
        print(json.dumps({key: value for key, value in summary.items() if key != "open"}, indent=2))
        for item in summary["open"]:
            print(f"{item['category']} | {item['confidence']} | {item['title']}")
        return 0
    if args.command == "report":
        from pathlib import Path

        from .reporting import REPORT_FILES, build_live_extract, run_report_file

        report_path = Path(args.db).resolve().parent / "reporting.sqlite"
        before_path = report_path.parent / "crm_snapshot.json"
        if not before_path.exists():
            print("crm_snapshot_missing")
            print("A pre-change account file is required for balance comparisons. No CRM call was made.")
            return 2
        built = build_live_extract(report_path, Path(args.db), before_path)
        print(f"extract={built}")
        print("point_in_time=true writes=0")
        connection = sqlite3.connect(built)
        connection.row_factory = sqlite3.Row
        for name in REPORT_FILES:
            print(f"\n## {name}")
            for rows in run_report_file(connection, name):
                if not rows:
                    print("(no rows)")
                    continue
                print("\t".join(rows[0].keys()))
                for row in rows:
                    print("\t".join("" if value is None else str(value) for value in row.values()))
        connection.close()
        return 0
    if args.command == "serve":
        import os

        os.environ["BH_DB_PATH"] = args.db
        from streamlit.web import cli as streamlit_cli

        app = str((__import__("pathlib").Path(__file__).resolve().parent / "app.py"))
        sys.argv = [
            "streamlit",
            "run",
            app,
            "--server.port",
            str(args.port),
            "--server.address",
            "127.0.0.1",
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ]
        return streamlit_cli.main()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
