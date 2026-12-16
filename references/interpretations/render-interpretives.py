#!/usr/bin/env python3
"""Refresh the standalone viewer from the authoritative Markdown catalogue."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "interpretives.md"
VIEWER = HERE / "interpretives.html"
START = "/* CATALOGUE START */"
END = "/* CATALOGUE END */"
LINK = re.compile(r"^\[([^\]]+)\]\((https://[^\s)]+)\)$")
ROW = re.compile(r"^\| (?:\d\d-|IA-|IC-|FR-)")


def parse_link(value):
  if value == "—":
    return "", ""
  match = LINK.fullmatch(value)
  if not match:
    raise ValueError(f"Invalid catalogue link: {value}")
  return match.groups()


def parse_catalogue(source):
  entries = []
  if "## Publication notes" not in source or "## Sources" not in source:
    raise ValueError("Missing publication notes or sources section")
  note_section = source.split("## Publication notes", 1)[1].split("## Sources", 1)[0]
  notes = {}
  for line in note_section.splitlines():
    match = re.match(r"^- \*\*(.+?):\*\* (.+)$", line)
    if match:
      release, note = match.groups()
      # Row details are plain text; their linked sources remain in the Markdown.
      note = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", note)
      notes.setdefault(release, []).append(note)
  for line in source.splitlines():
    if not ROW.match(line):
      continue
    fields = [part.strip().replace(r"\|", "|") for part in re.split(r"(?<!\\)\|", line)[1:-1]]
    if len(fields) != 10:
      raise ValueError(f"Expected 10 columns, got {len(fields)}: {line}")
    release, date, title, file_no, fr_date, cite_cell, issue_cell, status, commission_cell, separate_cell = fields
    cite, cite_url = parse_link(cite_cell)
    _, issue_url = parse_link(issue_cell)
    commission_format, commission_url = parse_link(commission_cell)
    separate_format, separate_url = parse_link(separate_cell)
    parsed = urlsplit(issue_url)
    match = re.fullmatch(r"page=(\d+)", parsed.fragment)
    page = int(match.group(1)) if match else None
    if status not in {"Checked", "Supplied", "Pending"} or (page is None) != (status == "Pending"):
      raise ValueError(f"Page status and anchor disagree for {release}")
    if page is not None and page < 1:
      raise ValueError(f"Invalid page for {release}")
    if not all((cite_url, issue_url, commission_url)):
      raise ValueError(f"Missing source links for {release}")
    entries.append({
      "index": len(entries) + 1,
      "release": release,
      "date": date,
      "title": title,
      "fileNo": file_no,
      "frDate": fr_date,
      "frCitation": cite,
      "citationUrl": cite_url,
      "issueUrl": parsed._replace(fragment="").geturl(),
      "pageUrl": issue_url if page else "",
      "page": page,
      "status": status,
      "commissionFormat": commission_format,
      "commissionUrl": commission_url,
      "separateFormat": separate_format,
      "separateUrl": separate_url,
      "notes": notes.get(release, []),
    })
  if not entries or len({entry["release"] for entry in entries}) != len(entries):
    raise ValueError("Catalogue has no releases or duplicate release identifiers")
  return entries


def render(source, viewer):
  if viewer.count(START) != 1 or viewer.count(END) != 1:
    raise ValueError("Expected a single embedded catalogue block")
  before, rest = viewer.split(START, 1)
  _, after = rest.split(END, 1)
  # Escape HTML-significant characters so even a title cannot end the script.
  payload = json.dumps(parse_catalogue(source), ensure_ascii=False, indent=2)
  payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
  return f"{before}{START}\nconst entries = {payload};\n{END}{after}"


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--check", action="store_true", help="Fail if the viewer is out of date")
  args = parser.parse_args()
  source = CATALOG.read_text(encoding="utf-8")
  viewer = VIEWER.read_text(encoding="utf-8")
  rendered = render(source, viewer)
  if args.check:
    if rendered != viewer:
      raise SystemExit("Viewer is stale. Run render-interpretives.py.")
  else:
    VIEWER.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
  main()
