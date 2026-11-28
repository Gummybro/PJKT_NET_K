import re
from datetime import datetime, timedelta, timezone

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def timestamp(value):
    try:
        # Windows/.NET emits seven fractional digits; Python 3.10 accepts at most six.
        raw = re.sub(r'(\.\d{6})\d+', r'\1', str(value).replace("Z", "+00:00"))
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            raise ValueError()
        dt = dt.astimezone(timezone.utc)
        if dt > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise ValueError()
        return dt.isoformat(timespec="milliseconds")
    except (ValueError, TypeError):
        raise ValueError("Timestamp must be ISO 8601 with timezone, not over 5 minutes in the future")


def normalize(row):
    if not isinstance(row, dict):
        raise ValueError("Each event must be an object")
    action = row.get("kind", row.get("action", ""))
    if not isinstance(action, str) or not isinstance(row.get("source"), str) or not isinstance(row.get("message"), str):
        raise ValueError("source, action/kind, and message must be strings")
    action = {"auth_failure": "login_failed", "auth_success": "login_success"}.get(action, action)
    source = str(row.get("source", ""))[:80]
    message = str(row.get("message", ""))[:4000]
    if not source or not action or not message:
        raise ValueError("source, action (or kind), and message are required")
    severity = row.get("severity", "low")
    if severity not in ["info", "low", "medium", "high", "critical"]:
        raise ValueError("Invalid severity")
    details = row.get("details", {})
    if not isinstance(details, dict):
        raise ValueError("details must be an object")
    port = row.get("port")
    if port not in (None, ""):
        try:
            port = int(port)
            if not 0 <= port <= 65535:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError("port must be an integer between 0 and 65535")
    # Provenance and live dataset are selected by the authenticated endpoint, never by a log.
    return dict(ts=timestamp(row.get("timestamp", row.get("ts", now()))), source=source,
                action=str(action)[:80], message=message, severity=severity,
                host=str(row.get("host", "unknown"))[:120],
                ip=str(row.get("ip", "unknown"))[:80], user=str(row.get("username", row.get("user", "unknown")))[:120],
                port=port, origin="collector",
                dataset="live", external_id=str(row["external_id"])[:180] if row.get("external_id") else None,
                details=details)
