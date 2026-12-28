"""Offline, approval-gated executive qualification and tracker-field preview.

No Airtable/n8n client, network requests, record mutations, or live-data discovery.
Use fictional fixtures only for this integration stage.
"""
import json
import argparse
import hashlib
from pathlib import Path
from qualification import canonical_url, review_batch, source_key
from relay import norm

WEIGHTS = {
    "leadership_revenue": 20, "experience": 20, "compensation": 20,
    "financial_health": 10, "progression": 10, "access": 10,
    "product": 5, "location": 5,
}
# Human-readable schema contract; never contains an Airtable base/table/field ID.
FIELD_TYPES = {
    "Executive Score": "number",
    "Executive Score Evidence": "multilineText",
    "Next Action": "singleLineText",
}


def _digest(parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def intake_key(item):
    """Match the same posting within a message or digest, when identifiable."""
    digest_id = item.get("source_digest_id")
    message_id = item.get("source_message_id")
    for value in (digest_id, message_id):
        if value is not None and (not isinstance(value, str) or not value.strip() or len(value) > 512):
            raise ValueError("Invalid private source identifier")
    origin_id = digest_id or message_id
    if origin_id is None:
        return None
    posting = source_key(item.get("source_identity"))
    if posting is None:
        # A message with no scoped ID can contain several roles. URL and role
        # together distinguish URL-backed entries without assuming one lead.
        url = item.get("official_url")
        role = norm(item.get("role") or "")
        if not url or not role:
            return None
        posting = ["url", canonical_url(url), role]
    prefix = "digest:" if digest_id else "message:"
    return prefix + _digest([origin_id.strip(), posting])


def _keyset(value, prefixes):
    if not isinstance(value, list) or len(value) > 10000:
        raise ValueError("Invalid known-key collection")
    import re
    if any(not isinstance(v, str) or not re.fullmatch(r"(?:" + "|".join(prefixes) + r"):[a-f0-9]{64}", v) for v in value):
        raise ValueError("Invalid known-key format")
    return set(value)


def _tier(earned, assessable):
    if assessable != 100:
        return None
    return "90+" if earned >= 90 else "80–89" if earned >= 80 else "70–79" if earned >= 70 else "<70"


def preview_batch(payload):
    """Validate supplied evidence; create only an inert, human-reviewable preview."""
    if not isinstance(payload, dict) or payload.get("fictional") is not True:
        raise ValueError("This integration preview requires fictional=true")
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        raise ValueError("Invalid profile")
    criteria = profile.get("criteria")
    if not isinstance(criteria, list) or len(criteria) != len(WEIGHTS):
        raise ValueError("Exactly eight executive criteria required")
    if any(not isinstance(c, dict) for c in criteria):
        raise ValueError("Invalid criterion")
    if {c.get("id"): c.get("weight") for c in criteria} != WEIGHTS:
        raise ValueError("Executive weights do not match the approved preview policy")

    known_intake = _keyset(payload.get("known_intake_keys", []), ("digest", "message"))
    excluded = _keyset(payload.get("excluded_possible_keys", []), ("possible",))
    excluded_canonical = _keyset(payload.get("excluded_canonical_keys", []), ("source", "url"))
    items = payload.get("opportunities")
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError("Invalid opportunity batch")
    # Validate confidence before qualification so bad inputs cannot become proposals.
    invalid = set()
    confidence = {}
    for i, item in enumerate(items):
        try:
            if not isinstance(item, dict):
                raise ValueError("Invalid item")
            ev = item.get("evidence", {})
            if not isinstance(ev, dict):
                raise ValueError("Invalid evidence")
            confidence[i] = {}
            for name, obs in ev.items():
                if obs is None:
                    continue
                if not isinstance(obs, dict):
                    raise ValueError("Invalid evidence observation")
                c = obs.get("confidence")
                if type(c) not in (int, float) or not 0 <= c <= 1:
                    raise ValueError("Each assessed component requires confidence 0–1")
                confidence[i][name] = c
            intake_key(item)
        except (KeyError, TypeError, ValueError, AttributeError):
            invalid.add(i)
    # Do not let invalid records poison deduplication state in the offline engine.
    eligible = [(i, item) for i, item in enumerate(items) if i not in invalid]
    qualified = review_batch(dict(payload, schema_version="qualification-1",
                                   opportunities=[item for _, item in eligible]))
    output = []
    for error in qualified["errors"]:
        invalid.add(eligible[error["index"]][0])
    for row in qualified["results"]:
        i, item = eligible[row["index"]]
        key = intake_key(item)
        intake_duplicate = key is not None and key in known_intake
        if key:
            known_intake.add(key)
        held = (row["exact_duplicate"] or row["possible_duplicate"] or intake_duplicate
                or row["possible_duplicate_key"] in excluded
                or row["canonical_key"] in excluded_canonical
                or row["url_key"] in excluded_canonical)
        if held:
            action = "hold_duplicate_or_excluded"
        elif row["verification"]["state"] != "listed":
            action = "verify_official_evidence"
        elif row["provisional"]:
            action = "collect_evidence"
        else:
            # A supplied listing still needs independent official evidence before promotion.
            action = "human_review_supplied_evidence"
        details = [dict(c, confidence=confidence[i][c["id"]])
                   if c["state"] == "assessed" else c for c in row["criteria"]]
        evidence = {
            "earned_points": row["earned_points"],
            "assessable_points": row["assessable_points"],
            "coverage_percent": row["coverage_percent"],
            "known_data_fit_percent": row["known_data_fit_percent"],
            "provisional": row["provisional"],
            "complete_score_tier": _tier(row["earned_points"], row["assessable_points"]),
            "criteria": details,
            "verification_provenance": "supplied_only",
            "requires_independent_official_verification": True,
        }
        # Names only: no record IDs, writable API request, status or live flag.
        fields = None if held else {
            "Executive Score": row["earned_points"],
            "Executive Score Evidence": json.dumps(evidence, ensure_ascii=False, sort_keys=True),
            "Next Action": action,
        }
        output.append({
            "index": i, "action": action, "human_approval_required": True,
            "promotion_allowed": False, "preview_fields": fields,
            "canonical_key": row["canonical_key"], "url_key": row["url_key"],
            "possible_duplicate_key": row["possible_duplicate_key"],
            "intake_key": key,
        })
    output.extend({"index": i, "action": "hold_invalid_input", "human_approval_required": True,
                   "promotion_allowed": False, "preview_fields": None} for i in sorted(invalid))
    return {
        "mode": "fictional_read_only_preview", "external_writes": 0,
        "field_contract": FIELD_TYPES, "results": sorted(output, key=lambda x: x["index"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        report = preview_batch(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
