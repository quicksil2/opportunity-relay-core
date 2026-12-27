"""Bounded, read-only employer feed discovery; no tracker or application client."""
import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from qualification import canonical_url, identity
from relay import norm

PAGE = 100
MAX_PAGES = 20
MAX_BYTES = 8 * 1024 * 1024
MAX_BOARDS = 20
SLUG = re.compile(r"[A-Za-z0-9_-]{1,128}")
ASHBY_SLUG = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
ID = re.compile(r"[A-Za-z0-9_-]{1,256}")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def require_text(value, limit=256):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid text field")
    return value.strip()


def board_spec(raw):
    if not isinstance(raw, dict) or raw.get("provider") not in ("greenhouse", "lever", "ashby"):
        raise ValueError("Unknown provider")
    provider = raw["provider"]
    slug = raw.get("board")
    slug_pattern = ASHBY_SLUG if provider == "ashby" else SLUG
    if not isinstance(slug, str) or len(slug) > 128 or not slug_pattern.fullmatch(slug):
        raise ValueError("Invalid board slug")
    region = raw.get("region", "global")
    if region not in ("global", "eu") or (provider != "lever" and region != "global"):
        raise ValueError("Invalid provider region")
    return provider, slug, region, require_text(raw.get("company"))


def endpoint(spec, skip=0):
    provider, slug, region, _ = spec
    if provider == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    if provider == "ashby":
        return f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
    origin = "api.eu.lever.co" if region == "eu" else "api.lever.co"
    return f"https://{origin}/v0/postings/{slug}?" + urlencode({"mode": "json", "skip": skip, "limit": PAGE})


def read_json(url):
    # Called only with URLs constructed from validated board specs. Never fetch job URLs.
    req = Request(url, method="GET", headers={"Accept": "application/json", "User-Agent": "OpportunityRelayCore/discovery-1"})
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Feed exceeds size limit")
        return json.loads(body, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite JSON")))


def list_rows(payload, provider):
    if provider == "lever":
        rows = payload
    else:
        if not isinstance(payload, dict):
            raise ValueError("Invalid feed")
        rows = payload.get("jobs")
        if provider == "greenhouse":
            total = payload.get("meta", {}).get("total")
            if total is not None and (type(total) is not int or not isinstance(rows, list) or total != len(rows)):
                raise ValueError("Incomplete Greenhouse feed")
    if not isinstance(rows, list) or len(rows) > PAGE * MAX_PAGES:
        raise ValueError("Invalid or oversized feed")
    return rows


def amount(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid compensation amount")
    return value


def pay_component(row, ashby=False):
    if not isinstance(row, dict):
        raise ValueError("Invalid compensation component")
    kind = require_text(row.get("compensationType")) if ashby else "salary_range"
    currency = row.get("currencyCode" if ashby else "currency")
    interval = row.get("interval")
    if currency is not None:
        currency = require_text(currency, 16)
    if interval is not None:
        interval = require_text(interval, 64)
    low, high = (amount(row.get(k)) for k in (("minValue", "maxValue") if ashby else ("min", "max")))
    if low is not None and high is not None and low > high:
        raise ValueError("Invalid compensation range")
    return {"component": kind, "currency": currency, "interval": interval, "min": low, "max": high}


def compensation(provider, row):
    if provider == "lever":
        if row.get("salaryRange") is None:
            return None
        return {"source_reported_components": [pay_component(row["salaryRange"])], "ote": None}
    if provider != "ashby" or row.get("compensation") is None:
        return None
    pay = row["compensation"]
    if not isinstance(pay, dict):
        raise ValueError("Invalid compensation object")
    components = pay.get("summaryComponents", [])
    tiers = pay.get("compensationTiers", [])
    if not isinstance(components, list) or not isinstance(tiers, list) or len(components) > 100 or len(tiers) > 100:
        raise ValueError("Invalid compensation components")
    public_tiers = []
    for tier in tiers:
        if not isinstance(tier, dict):
            raise ValueError("Invalid compensation tier")
        items = tier.get("components", [])
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("Invalid compensation tier components")
        public_tiers.append({"title": require_text(tier["title"]) if tier.get("title") else None,
                             "components": [pay_component(c, True) for c in items]})
    return {"source_reported_components": [pay_component(c, True) for c in components],
            "tiers": public_tiers, "ote": None}


def locations(primary, secondary):
    primary = require_text(primary)
    if not isinstance(secondary, list) or len(secondary) > 100:
        raise ValueError("Invalid location list")
    return primary, list(dict.fromkeys([primary] + [require_text(x) for x in secondary]))


def lever_locations(primary, secondary):
    """Missing public location metadata is unknown, not a failed board."""
    def clean(value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Invalid Lever location type")
        # Public location text can have incidental whitespace; do not invent geography.
        cleaned = " ".join(value.split())
        return require_text(cleaned) if cleaned else None

    if secondary is None:
        secondary = []
    if not isinstance(secondary, list) or len(secondary) > 100:
        raise ValueError("Invalid Lever location list")
    primary = clean(primary)
    places = list(dict.fromkeys(x for x in [primary, *(clean(v) for v in secondary)] if x))
    if primary:
        return primary, places, "primary_reported"
    if places:
        return places[0], places, "secondary_only"
    return "Location undisclosed", [], "unknown"


def normalize(spec, row, checked_on):
    provider, slug, region, company = spec
    if not isinstance(row, dict):
        raise ValueError("Invalid posting")
    source_id = None
    location_status = "primary_reported"
    if provider == "greenhouse":
        if type(row.get("id")) is not int or row["id"] <= 0:
            raise ValueError("Invalid Greenhouse posting ID")
        source_id = str(row["id"])
        title, url = row.get("title"), row.get("absolute_url")
        place, places = locations(row["location"]["name"], [])
    elif provider == "lever":
        source_id = row.get("id")
        if not isinstance(source_id, str) or not ID.fullmatch(source_id):
            raise ValueError("Invalid Lever posting ID")
        title, url = row.get("text"), row.get("hostedUrl")
        cat = row["categories"]
        place, places, location_status = lever_locations(cat.get("location"), cat.get("allLocations", []))
    else:
        if type(row.get("isListed")) is not bool:
            raise ValueError("Unknown Ashby listing visibility")
        if not row["isListed"]:
            return None
        title, url = row.get("title"), row.get("jobUrl")
        secondary = row.get("secondaryLocations", [])
        if not isinstance(secondary, list):
            raise ValueError("Invalid secondary locations")
        place, places = locations(row.get("location"), [x["location"] for x in secondary])
        # Ashby's public feed documents jobUrl, not a stable requisition field.
        # Use the existing canonical URL identity rather than manufacture an ID.
    official = require_text(url, 2000)
    canonical = canonical_url(official)
    parsed = urlsplit(canonical)
    # Hosted URL is evidence, never a network target. Require the documented host
    # for Lever and Ashby; Greenhouse may use employer-hosted URLs.
    if provider == "lever" and parsed.hostname != ("jobs.eu.lever.co" if region == "eu" else "jobs.lever.co"):
        raise ValueError("Unexpected Lever hosted URL")
    if provider == "ashby" and parsed.hostname != "jobs.ashbyhq.com":
        raise ValueError("Unexpected Ashby hosted URL")
    if provider in ("lever", "ashby"):
        if parsed.port not in (None, 443):
            raise ValueError("Unexpected hosted URL port")
        segments = [part for part in parsed.path.split("/") if part]
        if len(segments) < 2 or segments[0].casefold() != slug.casefold():
            raise ValueError("Hosted URL board mismatch")
        if provider == "lever" and segments[1] != source_id:
            raise ValueError("Hosted URL posting mismatch")
    item = {"company": company, "role": require_text(title), "location": place, "official_url": official,
            "verification": {"state": "listed", "checked_on": checked_on.isoformat(), "source_url": endpoint(spec)},
            "evidence": {}}
    if source_id is not None:
        item["source_identity"] = {"provider": provider, "board": f"{region}:{slug}" if provider == "lever" else slug,
                                   "requisition_id": source_id}
    key, url_key, possible = identity(item)
    return {"opportunity": item, "provider": provider, "board": slug, "region": region,
            "locations": places, "location_status": location_status, "canonical_key": key, "url_key": url_key, "possible_duplicate_key": possible,
            "compensation_evidence": compensation(provider, row)}


def board_snapshot(spec, get, checked_on):
    provider = spec[0]
    seen, results = set(), []
    pages = 0
    for page in range(MAX_PAGES if provider == "lever" else 1):
        page_url = endpoint(spec, page * PAGE)
        rows = list_rows(get(page_url), provider)
        pages += 1
        if provider == "lever" and len(rows) > PAGE:
            raise ValueError("Lever pagination size exceeded")
        for row in rows:
            record = normalize(spec, row, checked_on)
            if record is None:
                continue
            record["opportunity"]["verification"]["source_url"] = page_url
            key = record["canonical_key"]
            if key in seen:
                raise ValueError("Duplicate canonical posting within board")
            seen.add(key)
            results.append(record)
        if provider != "lever" or len(rows) < PAGE:
            return results, pages
    raise ValueError("Lever pagination limit reached; snapshot incomplete")


def contains(text, phrase):
    return f" {norm(phrase)} " in f" {norm(text)} "


def phrases(config, name, required=False):
    values = config.get(name, [])
    if not isinstance(values, list) or len(values) > 100 or (required and not values):
        raise ValueError("Invalid filter list")
    result = [require_text(v, 100) for v in values]
    if any(not norm(t) for t in result):
        raise ValueError("Invalid filter phrase")
    return result


def scan(config, get, checked_on, *, live=False):
    if not isinstance(config, dict) or type(checked_on) is not date:
        raise ValueError("Invalid scan configuration or date")
    boards = config.get("boards")
    if not isinstance(boards, list) or not 1 <= len(boards) <= MAX_BOARDS:
        raise ValueError("Provide 1–20 explicitly selected boards")
    specs = [board_spec(x) for x in boards]
    keys = [(p, b.casefold(), r) for p, b, r, _ in specs]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate configured board")
    if live and any(x.get("permitted") is not True for x in boards):
        raise ValueError("Review provider and employer permission for each board before live use")
    titles = phrases(config, "titles", True)
    excludes = phrases(config, "exclude_titles")
    regions = phrases(config, "locations", True)
    seen, urls, fingerprints = set(), set(), set()
    matches, reports = [], []
    for spec in specs:
        provider, board, region, company = spec
        report = {"provider": provider, "board": board, "region": region, "company": company,
                  "source_url": endpoint(spec), "checked_on": checked_on.isoformat()}
        try:
            rows, pages = board_snapshot(spec, get, checked_on)
        except (OSError, URLError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            reports.append(dict(report, status="source_unavailable", error_type=type(exc).__name__,
                                snapshot_complete=False, matched=None))
            continue
        count = 0
        unlocated = sum(r["location_status"] == "unknown" for r in rows)
        secondary_only = sum(r["location_status"] == "secondary_only" for r in rows)
        unlocated_title_candidates = 0
        for row in rows:
            job = row["opportunity"]
            if (not any(contains(job["role"], t) for t in titles)
                    or any(contains(job["role"], t) for t in excludes)):
                continue
            if row["location_status"] == "unknown":
                unlocated_title_candidates += 1
                continue
            if not any(contains(place, t) for place in row["locations"] for t in regions):
                continue
            key, url, possible = row["canonical_key"], row["url_key"], row["possible_duplicate_key"]
            exact = key in seen
            overlap = url in urls or possible in fingerprints
            row["duplicate_review"] = "exact_duplicate" if exact else "possible_duplicate" if overlap else "none"
            row["human_review_required"] = True
            matches.append(row)
            count += 1
            seen.add(key)
            urls.add(url)
            fingerprints.add(possible)
        reports.append(dict(report, status="retrieved", snapshot_complete=True, pages=pages,
                            public_postings=len(rows), matched=count, unlocated_postings=unlocated,
                            secondary_only_postings=secondary_only, unlocated_title_candidates=unlocated_title_candidates))
    return {"schema_version": "discovery-1", "mode": "live_read_only" if live else "fictional_preview",
            "as_of": checked_on.isoformat(), "sources": reports, "matches": matches,
            "external_writes": 0, "promotion_allowed": False, "vacancy_closure_inferred": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixtures", type=Path, help="Fictional mapping of requested URL to JSON response")
    mode.add_argument("--live-read-only", action="store_true", help="GET only; each selected board must be permission reviewed")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8-sig"))
        if args.fixtures:
            fixture = json.loads(args.fixtures.read_text(encoding="utf-8-sig"))
            if not isinstance(fixture, dict) or fixture.get("fictional") is not True or not isinstance(fixture.get("responses"), dict):
                raise ValueError("Expected explicitly fictional responses")
            result = scan(config, lambda url: fixture["responses"][url], date.today())
        else:
            result = scan(config, read_json, date.today(), live=True)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    if any(r["status"] != "retrieved" for r in result["sources"]):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
