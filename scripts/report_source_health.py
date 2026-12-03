#!/usr/bin/env python3
"""Print public collection-health maintenance summary to GitHub Actions."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_health


def render(data):
    sources = data.get("sources", []) if isinstance(data, dict) else []
    total = sum(s.get("attempts", 0) for s in sources)
    successes = sum(s.get("successful_checks", 0) for s in sources)
    alerts = [s for s in sources if s.get("alert")]
    lines = ["### Source Monitor 2.0", "",
             f"Observed fetch reliability: **{successes}/{total}** actual checks "
             "in the seven-day rolling window. Deferred upstream backoff is excluded.",
             f"Sources requiring maintenance: **{len(alerts)}** of {len(sources)}.", ""]
    if alerts:
        lines += ["| Feed | Condition | Diagnosis |", "| --- | --- | --- |"]
        for s in alerts:
            safe = lambda text: str(text or "").replace("|", "/").replace("\n", " ")
            lines.append(f"| {safe(s.get('name'))} | {safe(s.get('condition'))} | {safe(s.get('alert'))} |")
    else:
        lines.append("No persistent maintenance alerts. Quiet or empty feeds are informational.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(render(source_health.load()))
