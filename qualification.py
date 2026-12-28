"""Evidence-based, deterministic qualification of an explicitly supplied review batch.

This module never fetches a URL, writes a tracker, or claims that supplied evidence
is independently verified. Keep actual candidate data in private input files.
"""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from relay import evidence_url, norm

MAX_BATCH = 100
TRACKING_KEYS = {"gclid", "fbclid", "msclkid", "gh_src", "ref_src"}
STATES = {"listed", "not_listed", "source_unavailable", "not_checked"}


def txt(value, label, limit=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {label}")
    return value.strip()


def iso(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected ISO date (YYYY-MM-DD)")
    return date.fromisoformat(value)


def number(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Invalid {label}; expected integer {low}–{high}")
    return value


def canonical_url(value):
    if not evidence_url(value):
        raise ValueError("Expected a valid HTTPS URL")
    u = urlsplit(value)
    if "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid HTTPS URL")
    params = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
              if not k.lower().startswith("utm_") and k.lower() not in TRACKING_KEYS]
    # Preserve meaningful query values and their order: some boards include a job ID there.
    netloc = u.netloc.lower()
    if netloc.endswith(":443"):
        netloc = netloc[:-4]
    return urlunsplit(("https", netloc, u.path or "/", urlencode(params), u.fragment))


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def criteria_config(profile):
    if not isinstance(profile, dict):
        raise ValueError("profile must be an object")
    rows = profile.get("criteria")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 30:
        raise ValueError("criteria must contain 1–30 entries")
    weights = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid criterion")
        key = txt(row.get("id"), "criterion ID", 64)
        if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or key in weights:
            raise ValueError("Criterion IDs must be unique lowercase identifiers")
        weights[key] = number(row.get("weight"), "weight", 1, 100)
    if sum(weights.values()) != 100:
        raise ValueError("Criterion weights must total 100")
    threshold = number(profile.get("priority_threshold", 80), "priority_threshold", 0, 100)
    max_age = number(profile.get("max_verification_age_days", 7), "max_verification_age_days", 0, 365)
    return weights, threshold, max_age


def source_key(source):
    if source is None:
        return None
    if not isinstance(source, dict):
        raise ValueError("source_identity must be an object")
    provider = txt(source.get("provider"), "provider", 64).lower()
    board = txt(source.get("board"), "board", 128).lower()
    req = txt(source.get("requisition_id"), "requisition ID", 256)
    return "source:" + digest(json.dumps([provider, board, req], separators=(",", ":")))


def identity(item):
    official = item.get("official_url")
    url_key = None if official is None else "url:" + digest(canonical_url(official))
    primary = source_key(item.get("source_identity"))
    parts = [norm(txt(item.get(k), k, 256)) for k in ("company", "role", "location")]
    if not all(parts):
        raise ValueError("Company, role and location require meaningful text")
    fingerprint = "possible:" + digest(json.dumps(parts, separators=(",", ":")))
    # No canonical ID means the title/company/location fingerprint is only a review flag.
    return primary or url_key, url_key, fingerprint


def verification(item, today, max_age):
    supplied = item.get("verification", {"state": "not_checked"})
    if not isinstance(supplied, dict) or supplied.get("state") not in STATES:
        raise ValueError("Invalid verification state")
    state = supplied["state"]
    if state == "not_checked":
        return {"state": "not_checked", "provenance": "supplied"}
    checked = iso(supplied.get("checked_on"))
    if checked > today:
        raise ValueError("Verification date cannot be in the future")
    source = supplied.get("source_url")
    if not evidence_url(source):
        raise ValueError("Verification needs a source HTTPS URL")
    # A freshness check is about the age of supplied evidence, not independent verification.
    fresh = (today - checked).days <= max_age
    result = {"state": state if fresh else "stale", "reported_state": state,
              "checked_on": checked.isoformat(), "source_url": source,
              "provenance": "supplied", "fresh": fresh}
    if state == "listed" and not item.get("official_url"):
        raise ValueError("Listed evidence needs a job URL")
    return result


def assess(item, weights, today, threshold, max_age, seen, possible):
    if not isinstance(item, dict):
        raise ValueError("Opportunity must be an object")
    company, role, location = (txt(item.get(k), k, 256) for k in ("company", "role", "location"))
    key, url_key, fingerprint = identity(item)
    # Distinct explicit requisition IDs are not collapsed by a shared URL.
    # URL overlap is comparison evidence even when a row only has a URL key.
    aliases = {k for k in (key, url_key) if k}
    duplicate = bool(key and key.startswith("source:") and key in seen)
    possible_duplicate = fingerprint in possible and not duplicate
    url_overlap = bool(url_key and url_key in seen and not duplicate)
    ver = verification(item, today, max_age)
    evidence = item.get("evidence", {})
    if not isinstance(evidence, dict) or set(evidence) - set(weights):
        raise ValueError("Evidence contains an unknown criterion")
    details, earned, assessable = [], 0, 0
    for criterion, weight in weights.items():
        obs = evidence.get(criterion)
        if obs is None:
            details.append({"id": criterion, "weight": weight, "state": "unknown"})
            continue
        if not isinstance(obs, dict):
            raise ValueError("Criterion evidence must be an object or null")
        pts = number(obs.get("points"), "points", 0, weight)
        observed = iso(obs.get("observed_on"))
        if observed > today:
            raise ValueError("Evidence date cannot be in the future")
        ref = txt(obs.get("reference"), "evidence reference", 512)
        reason = txt(obs.get("reason"), "evidence reason", 1000)
        # A reference may be a private local evidence ID, never a URL to be fetched.
        details.append({"id": criterion, "weight": weight, "state": "assessed",
                        "points": pts, "observed_on": observed.isoformat(),
                        "reference": ref, "reason": reason})
        earned += pts
        assessable += weight
    if duplicate:
        action = "duplicate_review"
    elif possible_duplicate or url_overlap:
        action = "compare_possible_duplicate"
    elif ver["state"] != "listed":
        action = "verify_listing"
    elif assessable != 100:
        action = "collect_evidence"
    elif earned >= threshold:
        action = "prioritise_review"
    else:
        action = "review"
    seen.update(aliases)
    possible.add(fingerprint)
    return {"company": company, "role": role, "location": location,
            "official_url": item.get("official_url"), "canonical_key": key,
            "url_key": url_key, "possible_duplicate_key": fingerprint,
            "exact_duplicate": duplicate, "possible_duplicate": possible_duplicate or url_overlap,
            "verification": ver, "earned_points": earned, "assessable_points": assessable,
            "coverage_percent": assessable,
            "known_data_fit_percent": round(earned / assessable * 100, 2) if assessable else None,
            "provisional": assessable < 100, "criteria": details, "next_action": action,
            "human_approval_required": True}


def review_batch(payload):
    if not isinstance(payload, dict) or payload.get("schema_version") != "qualification-1":
        raise ValueError("Expected schema_version qualification-1")
    today = iso(payload.get("as_of"))
    weights, threshold, max_age = criteria_config(payload.get("profile"))
    rows = payload.get("opportunities")
    if not isinstance(rows, list) or len(rows) > MAX_BATCH:
        raise ValueError("opportunities must be a list of at most 100 items")
    def keys(name, pattern):
        raw = payload.get(name, [])
        if not isinstance(raw, list) or len(raw) > 10000 or any(
                not isinstance(k, str) or not re.fullmatch(pattern, k) for k in raw):
            raise ValueError(f"Invalid {name}")
        return set(raw)
    seen = keys("known_canonical_keys", r"(source|url):[a-f0-9]{64}")
    possible = keys("known_possible_keys", r"possible:[a-f0-9]{64}")
    results, errors = [], []
    for index, row in enumerate(rows):
        try:
            results.append(dict(assess(row, weights, today, threshold, max_age, seen, possible), index=index))
        except (TypeError, KeyError, ValueError) as exc:
            errors.append({"index": index, "error": str(exc)})
    return {"schema_version": "qualification-1", "mode": "dry_run", "as_of": today.isoformat(),
            "results": results, "errors": errors, "external_writes": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = review_batch(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
