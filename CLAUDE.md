# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in tokens
```

## Run

```bash
# Scrape jobs -> Google Sheets
python tools/upwork_scraper.py --query "mcp" --limit 10
python tools/upwork_scraper.py --query "react typescript" --job-type hourly --experience Expert --sheet "Upwork - React"

# Generate proposals + cover letters from a Sheet
python tools/proposal_generator.py --sheet "Upwork - mcp"
python tools/proposal_generator.py --sheet "Upwork - mcp" --max-jobs 5 --model claude-haiku-4-5
python tools/proposal_generator.py --sheet "Upwork - mcp" --profile "Senior Python dev with 7 years experience"
```

## Project structure

```
tools/
  upwork_scraper.py      # scrape Upwork via Apify -> Google Sheets
  proposal_generator.py  # generate proposals + cover letters via Claude -> Google Sheets
  sheets.py              # shared Google Sheets helper (auth, write, format)
workflow/                # orchestration scripts that chain multiple tools
output/                  # legacy / local fallback (gitignored)
```

## Architecture

### upwork_scraper.py
Three stages:
1. **Trigger** — POST to Apify REST API to start actor `flash_mage/upwork`, returns `run_id`.
2. **Poll** — GET run status every 10 s until `SUCCEEDED`.
3. **Write** — Download dataset as JSON, write to Google Sheets via `sheets.py`.

### proposal_generator.py
1. **Read** — Load job rows from a Google Sheet tab (default: `Jobs`).
2. **Generate** — For each job, call Claude (`claude-sonnet-4-6` default) to generate a Proposal and a Cover Letter (streaming).
3. **Write** — Write results to a new tab (default: `Proposals`) in the same spreadsheet.

### sheets.py
Shared helper: Google auth (Service Account or OAuth), open/create spreadsheet, write rows with styled headers, set column widths.

## Google Sheets authentication

**Service Account (recommended):**
1. Google Cloud Console → APIs & Services → Credentials → Create Service Account
2. Download JSON key → save as `credentials.json` in project root
3. Share the spreadsheet with the service account email
4. Set `GOOGLE_CREDENTIALS_FILE=credentials.json` in `.env`

**OAuth (personal use):**
1. Set `GOOGLE_USE_OAUTH=true` in `.env`
2. First run opens a browser for consent; token saved to `token.json`

## Key constants

| Name | Location | Purpose |
|---|---|---|
| `ACTOR_ID` | `tools/upwork_scraper.py` | Apify actor (`flash_mage/upwork`) |
| `COLUMNS` | `tools/upwork_scraper.py` | Job columns written to Sheets |
| `DEFAULT_MODEL` | `tools/proposal_generator.py` | Claude model (`claude-sonnet-4-6`) |
| `PROPOSAL_SYSTEM_PROMPT` | `tools/proposal_generator.py` | System prompt for proposals |
| `COVER_LETTER_SYSTEM_PROMPT` | `tools/proposal_generator.py` | System prompt for cover letters |
