"""
Upwork Job Scraper via Apify API
Actor: flash_mage/upwork

Usage:
    python tools/upwork_scraper.py --query "python developer" --limit 50
    python tools/upwork_scraper.py --query "react typescript" --job-type hourly --experience Expert --sort newest
    python tools/upwork_scraper.py --query "mcp" --sheet "Upwork Jobs"

Requirements:
    pip install requests python-dotenv gspread google-auth
"""

import argparse
import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

from sheets import get_client, open_or_create, get_or_create_worksheet, write_jobs, set_column_widths

load_dotenv(Path(__file__).parents[1] / ".env")


# ─── CONFIG ──────────────────────────────────────────────────────────────────

ACTOR_ID   = "flash_mage/upwork"
APIFY_BASE = "https://api.apify.com/v2"

COLUMNS = [
    ("Title",              "title"),
    ("URL",                "url"),
    ("Job Type",           "job_type"),
    ("Budget",             "budget"),
    ("Experience Level",   "experience_level"),
    ("Posted",             "published_date"),
    ("Tags / Skills",      "skills"),
    ("Client Location",    "client_location"),
    ("Payment Verified",   "payment_verified"),
    ("Client Rating",      "client_rating"),
    ("Client Total Spent", "client_total_spent"),
    ("Proposals",          "proposals_count"),
    ("Description",        "description"),
]

COL_WIDTHS = {
    "Title":              45,
    "URL":                50,
    "Job Type":           12,
    "Budget":             18,
    "Experience Level":   18,
    "Posted":             22,
    "Tags / Skills":      45,
    "Client Location":    20,
    "Payment Verified":   16,
    "Client Rating":      14,
    "Client Total Spent": 18,
    "Proposals":          12,
    "Description":        80,
}


# ─── APIFY API ────────────────────────────────────────────────────────────────

def run_actor(api_token: str, input_data: dict) -> str:
    url    = f"{APIFY_BASE}/acts/{ACTOR_ID}/runs"
    params = {"token": api_token}
    resp   = requests.post(url, params=params, json=input_data, timeout=30)
    resp.raise_for_status()
    run_id = resp.json()["data"]["id"]
    print(f"[OK] Actor started - Run ID: {run_id}")
    return run_id


def wait_for_run(api_token: str, run_id: str, poll_interval: int = 10) -> dict:
    url    = f"{APIFY_BASE}/actor-runs/{run_id}"
    params = {"token": api_token}
    print("[...] Waiting for run to complete...", end="", flush=True)
    while True:
        resp   = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        data   = resp.json()["data"]
        status = data["status"]
        if status == "SUCCEEDED":
            print(" done!")
            return data
        elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Actor run {status}: {data.get('statusMessage', '')}")
        print(".", end="", flush=True)
        time.sleep(poll_interval)


def fetch_dataset(api_token: str, dataset_id: str) -> list[dict]:
    url    = f"{APIFY_BASE}/datasets/{dataset_id}/items"
    params = {"token": api_token, "format": "json", "clean": "true"}
    resp   = requests.get(url, params=params, timeout=60)
    resp.raise_for_status()
    items  = resp.json()
    print(f"[DATA] Fetched {len(items)} jobs from dataset.")
    return items


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def build_actor_input(args) -> dict:
    actor_input: dict = {
        "query": [args.query],
        "sort":  args.sort,
    }
    if args.limit:
        actor_input["limit"] = args.limit
    if args.job_type == "hourly":
        actor_input["hourly"] = True
        actor_input["fixed"]  = False
    elif args.job_type == "fixed":
        actor_input["hourly"] = False
        actor_input["fixed"]  = True
    if args.experience:
        level_map = {"Entry": "EntryLevel", "Intermediate": "IntermediateLevel", "Expert": "ExpertLevel"}
        actor_input["experience_level"] = [level_map[args.experience]]
    return actor_input


def main():
    parser = argparse.ArgumentParser(description="Scrape Upwork jobs via Apify -> Google Sheets")
    parser.add_argument("--query",      required=True, help="Search keyword, e.g. 'python scraping'")
    parser.add_argument("--limit",      type=int,      help="Max number of jobs to fetch")
    parser.add_argument("--job-type",   choices=["fixed", "hourly"])
    parser.add_argument("--experience", choices=["Entry", "Intermediate", "Expert"])
    parser.add_argument("--sort",       choices=["relevance", "newest"], default="newest")
    parser.add_argument("--sheet",      default="",    help="Google Spreadsheet title (auto-generated if omitted)")
    parser.add_argument("--tab",        default="Jobs", help="Worksheet tab name (default: Jobs)")
    parser.add_argument("--token",      default=os.environ.get("APIFY_TOKEN", ""))
    args = parser.parse_args()

    if not args.token:
        raise SystemExit("[ERR] Apify token required. Set APIFY_TOKEN in .env or use --token.")

    if not args.sheet:
        safe_query = args.query.replace(" ", "_")[:30]
        args.sheet = f"Upwork - {safe_query}"

    print(f"\n[SEARCH] Query : {args.query}")
    print(f"[INFO]   Limit : {args.limit or 'all'}")
    print(f"[INFO]   Sort  : {args.sort}")
    print(f"[INFO]   Sheet : {args.sheet}\n")

    actor_input = build_actor_input(args)
    print(f"[SEND] Actor input: {json.dumps(actor_input, indent=2)}\n")

    run_id   = run_actor(args.token, actor_input)
    run_info = wait_for_run(args.token, run_id)

    dataset_id = run_info["defaultDatasetId"]
    jobs       = fetch_dataset(args.token, dataset_id)

    if not jobs:
        print("[WARN] No jobs returned.")
        return

    if args.limit:
        jobs = jobs[: args.limit]

    # Write to Google Sheets
    gc = get_client()
    sh = open_or_create(gc, args.sheet)
    ws = get_or_create_worksheet(sh, args.tab, rows=len(jobs) + 10, cols=len(COLUMNS))

    write_jobs(ws, jobs, COLUMNS, args.query, tab_label="Jobs")
    set_column_widths(ws, COLUMNS, COL_WIDTHS)

    print(f"\n[OK] Done! {len(jobs)} jobs -> '{args.sheet}' / tab '{args.tab}'")
    print(f"[OK] URL: {sh.url}")


if __name__ == "__main__":
    main()
