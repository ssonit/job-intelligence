"""
Google Sheets helper — OAuth via config/token.json.

First run: opens browser to authorize Google account, saves token to config/token.json.
Subsequent runs: uses saved token automatically (no browser needed).

No Google Cloud Console setup required if you already have a token.json.
To generate one from scratch: run any tool once and follow the browser prompt.
"""

import os
from pathlib import Path

import gspread
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[1] / ".env")

ROOT       = Path(__file__).parents[1]
CONFIG_DIR = ROOT / "config"
TOKEN_PATH = CONFIG_DIR / "token.json"
CREDS_PATH = ROOT / os.environ.get("GOOGLE_CREDENTIALS_FILE", "credentials.json")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def get_client() -> gspread.Client:
    """Return authenticated gspread client using config/token.json."""
    CONFIG_DIR.mkdir(exist_ok=True)
    creds = None

    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDS_PATH.exists():
                raise FileNotFoundError(
                    f"credentials.json not found at '{CREDS_PATH}'.\n"
                    "Download from: console.cloud.google.com -> APIs & Services -> Credentials -> OAuth 2.0 Client"
                )
            flow  = InstalledAppFlow.from_client_secrets_file(str(CREDS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_PATH.write_text(creds.to_json())
        print(f"[AUTH] Token saved to {TOKEN_PATH}")

    return gspread.authorize(creds)


# ─── SPREADSHEET HELPERS ──────────────────────────────────────────────────────

def open_or_create(gc: gspread.Client, title: str) -> gspread.Spreadsheet:
    try:
        sh = gc.open(title)
        print(f"[SHEETS] Opened: '{title}' -> {sh.url}")
    except gspread.SpreadsheetNotFound:
        sh = gc.create(title)
        print(f"[SHEETS] Created: '{title}' -> {sh.url}")
    return sh


def get_or_create_worksheet(
    sh: gspread.Spreadsheet, tab_name: str, rows: int = 1000, cols: int = 30
) -> gspread.Worksheet:
    try:
        return sh.worksheet(tab_name)
    except gspread.WorksheetNotFound:
        return sh.add_worksheet(title=tab_name, rows=rows, cols=cols)


def write_jobs(
    ws: gspread.Worksheet,
    jobs: list[dict],
    columns: list[tuple[str, str]],
    query: str,
    tab_label: str = "Jobs",
) -> None:
    from datetime import datetime

    ws.clear()

    # Row 1: metadata
    n_cols  = len(columns)
    meta    = (
        f'Upwork {tab_label} — Query: "{query}"  |  '
        f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}  |  '
        f"Total: {len(jobs)}"
    )
    ws.update("A1", [[meta]])
    ws.merge_cells("A1", _col(n_cols) + "1")
    ws.format("A1", {
        "textFormat": {"bold": True, "fontSize": 11,
                       "foregroundColorStyle": {"rgbColor": _rgb("#1F4E79")}},
    })

    # Row 2: headers
    ws.update("A2", [[h for h, _ in columns]])
    ws.format(f"A2:{_col(n_cols)}2", {
        "backgroundColor": _rgb("#1F4E79"),
        "textFormat": {"bold": True, "foregroundColorStyle": {"rgbColor": _rgb("#FFFFFF")}},
        "horizontalAlignment": "CENTER",
        "wrapStrategy": "WRAP",
    })

    # Rows 3+: data
    rows_data = [[str(job.get(f) or "") for _, f in columns] for job in jobs]
    if rows_data:
        ws.update("A3", rows_data)

    # Alternating row colors
    for i in range(len(jobs)):
        r   = i + 3
        bg  = _rgb("#EBF3FB") if i % 2 == 0 else {"red": 1.0, "green": 1.0, "blue": 1.0}
        ws.format(f"A{r}:{_col(n_cols)}{r}", {
            "backgroundColor": bg, "verticalAlignment": "TOP", "wrapStrategy": "WRAP",
        })

    # Highlight Proposal / Cover Letter columns
    for idx, (header, _) in enumerate(columns, start=1):
        if header == "Proposal" and jobs:
            ws.format(f"{_col(idx)}3:{_col(idx)}{len(jobs)+2}",
                      {"backgroundColor": _rgb("#E8F5E9")})
        elif header == "Cover Letter" and jobs:
            ws.format(f"{_col(idx)}3:{_col(idx)}{len(jobs)+2}",
                      {"backgroundColor": _rgb("#FFF8E1")})

    ws.freeze(rows=2)
    print(f"[SHEETS] {len(jobs)} rows written to tab '{ws.title}'")


def set_column_widths(
    ws: gspread.Worksheet,
    columns: list[tuple[str, str]],
    widths: dict[str, int],
    px_per_char: int = 8,
) -> None:
    requests = [
        {
            "updateDimensionProperties": {
                "range": {"sheetId": ws.id, "dimension": "COLUMNS",
                          "startIndex": i, "endIndex": i + 1},
                "properties": {"pixelSize": widths.get(h, 20) * px_per_char},
                "fields": "pixelSize",
            }
        }
        for i, (h, _) in enumerate(columns)
    ]
    if requests:
        ws.spreadsheet.batch_update({"requests": requests})


# ─── UTILS ────────────────────────────────────────────────────────────────────

def _col(n: int) -> str:
    result = ""
    while n:
        n, r = divmod(n - 1, 26)
        result = chr(65 + r) + result
    return result


def _rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {
        "red":   int(h[0:2], 16) / 255,
        "green": int(h[2:4], 16) / 255,
        "blue":  int(h[4:6], 16) / 255,
    }
