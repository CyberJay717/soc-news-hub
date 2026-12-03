"""Bounded 7-day public fetch history; no user data and no article ranking."""
from __future__ import annotations
import datetime as dt
import json
import os
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "site/data/source-health.json"
MAX_CHECKS = 200
WINDOW_HOURS = 168
STATES = {"ok", "error", "rate_limited", "backoff"}

def as_time(value):
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=dt.timezone.utc) if parsed.tzinfo is None else parsed.astimezone(dt.timezone.utc)
    except (AttributeError, TypeError, ValueError):
        return None

def number(value):
    try:
        return max(0, int(value))
    except (ValueError, TypeError, OverflowError):
        return 0

def load(path=PATH):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("sources"), list):
            return data
    except (OSError, ValueError, UnicodeDecodeError):
        pass
    return {"schema_version": 1, "sources": []}

def save(data, path=PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    os.replace(tmp, path)

def update(previous, rows, now=None):
    """Sample wire format: [UTC time, status, parsed, rejected, new, retained, repeats].
    Defer/backoff is observed but excluded from the attempted-fetch denominator.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    now = now.replace(tzinfo=dt.timezone.utc) if now.tzinfo is None else now.astimezone(dt.timezone.utc)
    cutoff = now - dt.timedelta(hours=WINDOW_HOURS)
    old = {s["id"]: s for s in previous.get("sources", [])
           if isinstance(s, dict) and isinstance(s.get("id"), str)} if isinstance(previous, dict) and isinstance(previous.get("sources"), list) else {}
    result = []
    for source in rows:
        prior = old.get(source["id"], {})
        history = []
        for entry in prior.get("checks", []) if isinstance(prior.get("checks"), list) else []:
            if not isinstance(entry, list) or len(entry) != 7 or entry[1] not in STATES:
                continue
            moment = as_time(entry[0])
            if moment and cutoff <= moment <= now:
                history.append([moment.isoformat(), entry[1]] + [number(n) for n in entry[2:]])
        status = source.get("status", "error")
        paused = status == "rate_limited" and str(source.get("error") or "").startswith("Rate limited; waiting")
        state = "backoff" if paused else status if status in STATES else "error"
        checked = as_time(source.get("last_checked")) or now
        sample = [checked.isoformat(), state, number(source.get("fetched_items")),
                  number(source.get("rejected_entries")), number(source.get("new_items")),
                  number(source.get("count")), number(source.get("duplicate_items"))]
        history = [h for h in history if h[0] != sample[0]]
        history.append(sample)
        history.sort(key=lambda h: h[0])
        history = history[-MAX_CHECKS:]
        attempts = [e for e in history if e[1] != "backoff"]
        successful = sum(e[1] == "ok" for e in attempts)
        total = len(attempts)
        rate = round(100 * successful / total, 1) if total else None
        streak = number(source.get("consecutive_failures"))
        unusable = len(attempts) >= 3 and all(e[1] == "ok" and not e[2] and e[3] > 0 for e in attempts[-3:])
        alert = None
        if status != "ok" and streak >= 3:
            alert = "Repeated fetch failures: " + str(streak) + " checks"
        elif unusable:
            alert = "Three checks contained RSS entries but none were usable"
        elif total >= 12 and rate is not None and rate < 80:
            alert = "Observed seven-day fetch success below 80%"
        if status == "rate_limited":
            condition = "rate_limited"
        elif status != "ok" and streak >= 3:
            condition = "failed"
        elif status == "error" or unusable or (total >= 12 and rate is not None and rate < 90):
            condition = "degraded"
        else:
            condition = source.get("health") or "unknown"
        result.append({
            "id": source["id"], "name": source.get("name"), "type": source.get("type"),
            "condition": condition, "status": status, "attempts": total,
            "successful_checks": successful, "success_rate": rate,
            "consecutive_failures": streak, "last_success": source.get("last_success"),
            "latest_article": source.get("latest_article"), "last_checked": sample[0],
            "last_error": source.get("error") if status != "ok" else None,
            "recovered": status == "ok" and prior.get("status") in ("error", "rate_limited") and number(prior.get("consecutive_failures")) > 0,
            "alert": alert,
            "last": {"parsed": sample[2], "rejected": sample[3], "new": sample[4],
                     "retained": sample[5], "repeated": sample[6]},
            "checks": history
        })
    return {"schema_version": 1, "checked": now.isoformat(),
            "window_hours": WINDOW_HOURS, "sources": result}
