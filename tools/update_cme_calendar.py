#!/usr/bin/env python3
"""Publish a validated broker-server-time CME CSV; never infer expirations.

CME_SOURCE_URL must point to a maintained, trusted CSV feed, NOT CME HTML.
This validates syntax and coverage, not the authority/completeness of its content.
"""
import datetime as dt
import os
from pathlib import Path
import sys
import urllib.request

MAX_BYTES = 1024 * 1024
FMT = "%Y.%m.%d %H:%M"


def timestamp(value):
    parsed = dt.datetime.strptime(value, FMT)
    if parsed.strftime(FMT) != value:
        raise ValueError("Timestamp must be exactly YYYY.MM.DD HH:MI")
    return parsed


def validate(text):
    lines = [line.strip() for line in text.lstrip("\ufeff").splitlines() if line.strip()]
    metadata = {}
    dates = []
    header = False
    for line in lines:
        if not header:
            if line == "expiry":
                header = True
                continue
            key, sep, value = line.partition("=")
            if not sep or key not in {"timezone", "coverage_from", "coverage_until"} or key in metadata:
                raise ValueError("Unknown/duplicate metadata or missing expiry header")
            metadata[key] = value
        else:
            dates.append(timestamp(line))
    if not header or metadata.get("timezone") != "server":
        raise ValueError("Expected timezone=server and expiry header")
    if set(metadata) != {"timezone", "coverage_from", "coverage_until"}:
        raise ValueError("Explicit verified coverage is required by this publisher")
    start = timestamp(metadata["coverage_from"])
    end = timestamp(metadata["coverage_until"])
    if start >= end or not dates or len(dates) != len(set(dates)):
        raise ValueError("Invalid coverage, empty schedule, or duplicate expirations")
    if any(not start <= date <= end for date in dates):
        raise ValueError("Expiration outside declared coverage")
    # No UTC-vs-server comparison here: the feed is already in broker server time.
    # EA is responsible for comparing coverage and freshness at runtime.
    return "\n".join([
        "timezone=server",
        "coverage_from=" + start.strftime(FMT),
        "coverage_until=" + end.strftime(FMT),
        "expiry",
        *(date.strftime(FMT) for date in sorted(dates)),
        "",
    ])


def main():
    url = os.environ.get("CME_SOURCE_URL", "").strip()
    if not url.startswith("https://"):
        raise ValueError("Set CME_SOURCE_URL to a verified HTTPS CSV source")
    request = urllib.request.Request(url, headers={"User-Agent": "CME-CSV-Publisher/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200 or not response.url.startswith("https://"):
            raise ValueError("Expected HTTP 200 over HTTPS")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Feed exceeds 1 MiB")
    result = validate(data.decode("utf-8-sig"))
    output = Path("calendar/cme.csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(result, encoding="utf-8", newline="\n")
    temporary.replace(output)
    print("Published validated CSV; source timezone and schedule accuracy remain publisher responsibilities.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Calendar update rejected; previous CSV unchanged: {exc}", file=sys.stderr)
        sys.exit(1)
