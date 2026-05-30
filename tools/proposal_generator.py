"""
Upwork Proposal + Cover Letter Generator
Reads jobs from a Google Sheet tab and writes proposals + cover letters back to a new tab.

Usage:
    python tools/proposal_generator.py --sheet "Upwork - mcp"
    python tools/proposal_generator.py --sheet "Upwork - mcp" --source-tab Jobs --dest-tab Proposals
    python tools/proposal_generator.py --sheet "Upwork - mcp" --max-jobs 5 --model claude-haiku-4-5
    python tools/proposal_generator.py --sheet "Upwork - mcp" --profile "Senior Python dev with 7 years experience"

Requirements:
    pip install anthropic python-dotenv gspread google-auth
"""

import argparse
import os
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from sheets import (
    get_client,
    open_or_create,
    get_or_create_worksheet,
    write_jobs,
    set_column_widths,
)

load_dotenv(Path(__file__).parents[1] / ".env")

DEFAULT_MODEL   = "claude-sonnet-4-6"
DEFAULT_PROFILE = (
    "Experienced software developer with expertise in Python, JavaScript/TypeScript, "
    "REST APIs, and cloud platforms. Strong background in automation, data processing, "
    "and building scalable web applications."
)

PROPOSAL_SYSTEM_PROMPT = """\
You are an expert Upwork proposal writer. Your proposals are concise, personalized, \
and directly address the client's specific needs. You write in a natural, professional \
tone — no fluff, no generic phrases like "I am excited to apply".

Structure every proposal as:
1. Hook (1-2 sentences) — show you read the job post and understand the core need.
2. Relevant experience (2-3 sentences) — specific skills/projects that match this job.
3. Approach (1-2 sentences) — how you would tackle this specific task.
4. Call to action (1 sentence) — invite a conversation.

Keep it under 200 words.\
"""

COVER_LETTER_SYSTEM_PROMPT = """\
You are an expert cover letter writer for freelancers. Write formal, personalized cover \
letters that stand out. Use a professional tone — warm but not sycophantic.

Structure every cover letter as:
1. Opening paragraph — address the client by role if possible, state the position and \
   show you understand their business need (2-3 sentences).
2. Experience paragraph — highlight 2-3 specific, relevant achievements or projects \
   that directly map to this job's requirements (3-4 sentences).
3. Value paragraph — explain exactly how you will solve their problem and what makes \
   you the right choice (2-3 sentences).
4. Closing — professional sign-off with a clear next step (1-2 sentences).

Keep it under 300 words. Do NOT include "Dear Hiring Manager" — address the client's \
actual role or company if available, otherwise start with the opening paragraph directly.\
"""

PROPOSAL_COLUMNS = [
    ("Title",            "Title"),
    ("URL",              "URL"),
    ("Job Type",         "Job Type"),
    ("Budget",           "Budget"),
    ("Experience Level", "Experience Level"),
    ("Posted",           "Posted"),
    ("Tags / Skills",    "Tags / Skills"),
    ("Description",      "Description"),
    ("Proposal",         "proposal"),
    ("Cover Letter",     "cover_letter"),
]

COL_WIDTHS = {
    "Title":            45,
    "URL":              50,
    "Job Type":         12,
    "Budget":           18,
    "Experience Level": 18,
    "Posted":           22,
    "Tags / Skills":    45,
    "Description":      60,
    "Proposal":         80,
    "Cover Letter":     80,
}


# ─── SHEETS READER ────────────────────────────────────────────────────────────

def load_jobs_from_sheet(sh, tab_name: str) -> list[dict]:
    """Read job rows from a Google Sheet tab."""
    ws      = sh.worksheet(tab_name)
    records = ws.get_all_records(head=2)   # row 2 is the header
    print(f"[SHEETS] Loaded {len(records)} jobs from tab '{tab_name}'")
    return records


# ─── PROPOSAL GENERATION ──────────────────────────────────────────────────────

def build_user_prompt(job: dict, profile: str) -> str:
    return f"""\
## My Profile
{profile}

## Job Post
**Title:** {job.get("Title") or ""}
**Budget:** {job.get("Budget") or ""}
**Experience Level:** {job.get("Experience Level") or ""}
**Skills Required:** {job.get("Tags / Skills") or ""}

**Description:**
{str(job.get("Description") or "")[:2000]}

Write the content following the structure in your instructions.\
"""


def generate_content(
    client: anthropic.Anthropic,
    job: dict,
    profile: str,
    model: str,
    system_prompt: str,
    label: str,
) -> str:
    print(f"  [{label}] ", end="", flush=True)
    full_text = []
    with client.messages.stream(
        model=model,
        max_tokens=1024,
        thinking={"type": "adaptive"},
        system=system_prompt,
        messages=[{"role": "user", "content": build_user_prompt(job, profile)}],
    ) as stream:
        for text in stream.text_stream:
            full_text.append(text)
            print(text, end="", flush=True)
    print()
    return "".join(full_text)


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate proposals + cover letters from a Google Sheet"
    )
    parser.add_argument("--sheet",       required=True,   help="Google Spreadsheet title")
    parser.add_argument("--source-tab",  default="Jobs",  help="Tab to read jobs from (default: Jobs)")
    parser.add_argument("--dest-tab",    default="Proposals", help="Tab to write results to (default: Proposals)")
    parser.add_argument("--profile",     default=DEFAULT_PROFILE)
    parser.add_argument("--max-jobs",    type=int, default=0)
    parser.add_argument("--model",       default=DEFAULT_MODEL)
    parser.add_argument("--api-key",     default=os.environ.get("ANTHROPIC_API_KEY", ""))
    args = parser.parse_args()

    if not args.api_key:
        raise SystemExit("[ERR] ANTHROPIC_API_KEY required. Set it in .env or use --api-key.")

    # Load jobs from Sheets
    gc   = get_client()
    sh   = gc.open(args.sheet)
    jobs = load_jobs_from_sheet(sh, args.source_tab)

    if args.max_jobs:
        jobs = jobs[: args.max_jobs]
        print(f"[INFO] Processing first {len(jobs)} jobs")

    # Generate proposals + cover letters
    ai = anthropic.Anthropic(api_key=args.api_key)
    print(f"\n[INFO] Generating with {args.model}...\n")

    for i, job in enumerate(jobs, start=1):
        title = job.get("Title") or f"Job #{i}"
        print(f"[{i}/{len(jobs)}] {title[:80]}")
        print("-" * 60)

        job["proposal"] = generate_content(
            ai, job, args.profile, args.model,
            PROPOSAL_SYSTEM_PROMPT, "Proposal",
        )
        job["cover_letter"] = generate_content(
            ai, job, args.profile, args.model,
            COVER_LETTER_SYSTEM_PROMPT, "Cover Letter",
        )
        print()

        if i < len(jobs):
            time.sleep(0.5)

    # Write results to Sheets
    query = args.sheet.replace("Upwork - ", "")
    ws    = get_or_create_worksheet(sh, args.dest_tab, rows=len(jobs) + 10, cols=len(PROPOSAL_COLUMNS))
    write_jobs(ws, jobs, PROPOSAL_COLUMNS, query, tab_label="Proposals")
    set_column_widths(ws, PROPOSAL_COLUMNS, COL_WIDTHS)

    print(f"\n[OK] Done! {len(jobs)} proposals + cover letters -> '{args.sheet}' / tab '{args.dest_tab}'")
    print(f"[OK] URL: {sh.url}")


if __name__ == "__main__":
    main()
