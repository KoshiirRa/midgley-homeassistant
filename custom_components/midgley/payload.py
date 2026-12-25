"""Defensive readers for optional fields in Midgley combined payloads.

Older feeds and gateways don't carry every field, so each reader returns an
empty/None value instead of raising when a key is missing or has a new shape.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def as_dict(value: Any) -> Dict[str, Any]:
    """Return value if it is a dict, otherwise an empty dict."""
    return value if isinstance(value, dict) else {}


def _as_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def extract_provenance(live: Any) -> Dict[str, Any]:
    """Flatten `live_lookup.provenance` (served vs requested granularity, cache)."""
    live = as_dict(live)
    prov = as_dict(live.get("provenance"))
    is_fallback = prov.get("is_fallback_granularity")
    return {
        "source": prov.get("source") or live.get("source"),
        "requested_granularity": prov.get("requested_granularity"),
        "served_granularity": prov.get("served_granularity"),
        "is_fallback_granularity": bool(is_fallback) if is_fallback is not None else None,
        "cache_status": prov.get("cache_status"),
        "provenance_timestamp": prov.get("timestamp"),
    }


def extract_driver_summary(data: Any) -> Optional[str]:
    """Return `driver_breakdown.summary_text` from the top level or the forecast."""
    data = as_dict(data)
    for container in (data, as_dict(data.get("forecast"))):
        text = as_dict(container.get("driver_breakdown")).get("summary_text")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return None


def extract_key_drivers(data: Any) -> List[Dict[str, Any]]:
    """Normalise `key_drivers` to a list of dicts.

    Current feeds publish objects with `impact_dollars` and `share_pct`; older
    feeds published plain strings, which become `{"description": ...}`.
    """
    data = as_dict(data)
    raw = data.get("key_drivers")
    if not isinstance(raw, list):
        raw = as_dict(as_dict(data.get("forecast")).get("driver_breakdown")).get("key_drivers")
    if not isinstance(raw, list):
        return []

    drivers: List[Dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict):
            drivers.append(
                {
                    "category": item.get("category") or item.get("name"),
                    "description": item.get("description"),
                    "impact_dollars": _as_float(item.get("impact_dollars")),
                    "share_pct": _as_float(item.get("share_pct")),
                    "direction": item.get("direction"),
                }
            )
        elif isinstance(item, str) and item.strip():
            drivers.append({"description": item.strip()})
    return drivers


def extract_model_confidence(forecast: Any) -> Dict[str, Any]:
    """Return the model-confidence fields of the forecast block."""
    forecast = as_dict(forecast)
    return {
        "directional_hit_rate_historical": _as_float(forecast.get("directional_hit_rate_historical")),
        "historical_mae_dollars": _as_float(forecast.get("historical_mae_dollars")),
        "calibration_method": forecast.get("calibration_method"),
    }


def feed_age_hours(timestamp: Any, now: Optional[datetime] = None) -> Optional[float]:
    """Hours since the feed's own `timestamp` (naive values are taken as UTC)."""
    if not isinstance(timestamp, str) or not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return round((now - parsed).total_seconds() / 3600.0, 1)
