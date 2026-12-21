"""Deterministic opportunity qualification. No external requests or writes."""
import argparse
from datetime import date
import hashlib
import json
import re
import sys
import unicodedata
from urllib.parse import urlsplit

def norm(text):
    if not isinstance(text, str):
        raise ValueError("Expected text")
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))

def required_text(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {key}")
    return value.strip()

def evidence_url(value):
    if not isinstance(value, str) or any(c.isspace() or ord(c)<32 for c in value):
        return False
    try:
        u = urlsplit(value)
        _ = u.port
        return u.scheme == "https" and bool(u.hostname) and "@" not in u.netloc
    except (TypeError, ValueError):
        return False

def date_value(value):
    if not isinstance(value, str):
        raise ValueError("Invalid ISO date")
    return date.fromisoformat(value)

def key_for(company, role, location):
    # Conservative: a company/role/location match is a review flag, never a deletion.
    return hashlib.sha256("|".join(norm(x) for x in (company, role, location)).encode()).hexdigest()[:24]

def configuration(c):
    if not isinstance(c, dict):
        raise ValueError("Configuration must be an object")
    for k in ("role_terms","sectors","regions","work_models"):
        if not isinstance(c.get(k), list) or not 1 <= len(c[k]) <= 100 or not all(isinstance(x,str) and len(x) <= 128 and norm(x) for x in c[k]):
            raise ValueError(f"{k} must be a nonempty string list")
    target = c.get("target_ote")
    if isinstance(target,bool) or not isinstance(target,int) or target <= 0:
        raise ValueError("target_ote must be a positive integer")
    if not re.fullmatch(r"[A-Z]{3}", required_text(c,"currency")):
        raise ValueError("Expected three-letter currency code")
    days = c.get("max_verification_age_days",7)
    if type(days) is not int or days < 0:
        raise ValueError("max_verification_age_days must be a nonnegative integer")
    excluded = c.get("excluded_companies", [])
    if not isinstance(excluded,list) or len(excluded) > 500 or not all(isinstance(x,str) and len(x) <= 256 for x in excluded):
        raise ValueError("excluded_companies must be a string list")
    if type(c.get("require_target_ote", False)) is not bool:
        raise ValueError("Invalid require_target_ote")
    return c

def qualify(item, c, today, seen):
    if not isinstance(item,dict):
        raise ValueError("Opportunity must be an object")
    company, role = (required_text(item,k) for k in ("company","role"))
    location = item.get("location","")
    for field in ("company", "role", "location", "sector", "work_model", "source_id", "official_url", "verified_on"):
        value = item.get(field, "")
        if not isinstance(value, str) or len(value) > 2048:
            raise ValueError(f"Invalid {field}")
    if not norm(company) or not norm(role) or type(item.get("posting_live", False)) is not bool:
        raise ValueError("Invalid company, role or live flag")
    if "source_id" in item:
        required_text(item, "source_id")
    key = key_for(company, role, location)
    reasons, risks = [], []
    duplicate = key in seen
    # Substring phrase only when token boundaries match.
    def matches(value, terms):
        value = " " + norm(value) + " "
        return any(" " + norm(t) + " " in value for t in terms)
    score = 0
    criteria = (
        ("role", role, c["role_terms"], 35),
        ("sector", item.get("sector",""), c["sectors"], 25),
        ("location", location, c["regions"], 20),
        ("work_model", item.get("work_model",""), c["work_models"], 10),
    )
    for label,value,terms,weight in criteria:
        negative = label == "work_model" and re.search(
            r"\b(?:not|no|non|never|without) (?:fully )?(?:remote|hybrid)\b", norm(value))
        if matches(value,terms) and not negative:
            score += weight
            reasons.append(f"{label}: +{weight}")
        else:
            risks.append(f"{label}: unmatched or unverified")
    pay = item.get("ote")
    if pay is not None and (not isinstance(pay,dict) or type(pay.get("amount")) is not int or pay["amount"] <= 0):
        raise ValueError("ote must be null or an object with a positive integer amount")
    if pay and any(not isinstance(pay.get(k, ""), str) for k in ("currency", "source_url")):
        raise ValueError("Invalid compensation fields")
    compensation = "unknown"
    if pay and pay.get("currency") == c["currency"] and evidence_url(pay.get("source_url")):
        if pay["amount"] >= c["target_ote"]:
            compensation = "meets_target"
            score += 10
            reasons.append("compensation: +10 (reported OTE meets target)")
        else:
            compensation = "below_target"
            risks.append("reported OTE below target")
    else:
        risks.append("compensation unknown, unsupported, or different currency")
    url = item.get("official_url","")
    verified = False
    if item.get("posting_live") is True and evidence_url(url):
        try:
            age = (today-date_value(item.get("verified_on"))).days
            verified = 0 <= age <= c.get("max_verification_age_days",7)
        except (TypeError,ValueError):
            pass
    if not verified:
        risks.append("requires fresh official posting verification")
    excluded = norm(company) in {norm(x) for x in c.get("excluded_companies",[])}
    eligibility = "excluded" if excluded else "eligible_under_rules"
    if not excluded and c.get("require_target_ote"):
        if compensation == "below_target":
            eligibility = "below_target"
        elif compensation == "unknown":
            eligibility = "needs_evidence"
    if excluded:
        status = "excluded"
    elif duplicate:
        status = "duplicate_review"
    elif eligibility == "below_target":
        status = "review"
    elif not verified or eligibility == "needs_evidence":
        status = "verify"
    elif score >= 75:
        status = "prioritise_review"
    else:
        status = "review"
    seen.add(key)
    return {"source_id":item.get("source_id"), "eligibility":eligibility,
            "compensation":compensation, "verified_on":item.get("verified_on"),
            "ote_source_url":pay.get("source_url") if pay else None,
            "company":company,"role":role,"location":location,
            "official_url":url,"deduplication_key":key,"score":score,
            "status":status,"reasons":reasons,"risks":risks,
            "posting_verification":"reported_current" if verified else "not_established",
            "human_approval_required":True}

def run(payload):
    if not isinstance(payload,dict):
        raise ValueError("Payload must be an object")
    if payload.get("schema_version", "1") not in ("1", "2"):
        raise ValueError("Unsupported schema version")
    c = configuration(payload["config"])
    today = date_value(payload["as_of"])
    items = payload["opportunities"]
    if not isinstance(items,list):
        raise ValueError("opportunities must be a list")
    existing = payload.get("known_keys",[])
    if not isinstance(existing,list) or not all(isinstance(x,str) for x in existing):
        raise ValueError("known_keys must be a string list")
    if len(items) > 100 or len(existing) > 10000:
        raise ValueError("Batch limit exceeded")
    seen = set(existing)
    results, errors = [], []
    for index,item in enumerate(items):
        try:
            results.append(dict(qualify(item,c,today,seen), index=index))
        except (TypeError, ValueError, KeyError) as e:
            errors.append({"index":index,"error":str(e)})
    return {"schema_version":"2","mode":"dry_run","as_of":today.isoformat(),
            "results":results,"errors":errors,"counts":{s:sum(r["status"]==s for r in results)
            for s in ("excluded","duplicate_review","verify","prioritise_review","review")},
            "external_writes":0}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",help="JSON file or - for stdin")
    args = p.parse_args()
    try:
        if args.input == "-":
            payload=json.load(sys.stdin)
        else:
            with open(args.input,encoding="utf-8") as f: payload=json.load(f)
        result=run(payload)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return 1 if result["errors"] else 0
    except (ValueError,KeyError,TypeError,OSError) as e:
        print(f"Invalid input: {e}",file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
