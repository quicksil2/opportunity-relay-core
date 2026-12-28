"""Read-only discovery qualification against an explicitly complete tracker snapshot.

This is a review proposal generator, not an API client, writer or scheduler.
Private snapshots and evidence must stay out of the repository.
"""
import argparse
from datetime import date
import json
from pathlib import Path
from urllib.parse import urlsplit

from executive_preview import WEIGHTS, intake_key, _tier
from qualification import canonical_url, identity, review_batch, source_key
from relay import norm


def url_alias(value):
    """Return a structured alias for a known ATS posting, or a generic URL."""
    if not value:
        return None
    canonical = canonical_url(value)
    u = urlsplit(canonical)
    fragment = urlsplit(value).fragment
    generic = canonical + ('#' + fragment if fragment else '')
    if u.port is not None:
        return generic
    parts = u.path.strip('/').split('/')
    host = u.hostname
    if host in ('jobs.lever.co', 'jobs.eu.lever.co', 'jobs.ashbyhq.com') and len(parts) == 3 and parts[2] == 'apply':
        parts = parts[:2]
    if host in ('jobs.lever.co', 'jobs.eu.lever.co', 'jobs.ashbyhq.com') and len(parts) == 2 and all(parts):
        return (host, parts[0].casefold(), parts[1], u.query, fragment)
    if host in ('boards.greenhouse.io', 'job-boards.greenhouse.io') and len(parts) == 3 and all(parts) and parts[1] == 'jobs':
        return ('greenhouse', parts[0].casefold(), parts[2], u.query, fragment)
    return generic


def role_key(value):
    words = norm(value).split()
    substitutions = {'rvp': ['regional', 'vice', 'president'], 'avp': ['area', 'vice', 'president'], 'vp': ['vice', 'president']}
    return ' '.join(w for word in words for w in substitutions.get(word, [word]) if w != 'of')


def review(payload):
    if not isinstance(payload, dict) or payload.get('schema_version') != 'discovery-review-1':
        raise ValueError('Expected discovery-review-1')
    as_of = date.fromisoformat(payload['as_of'])
    discovery = payload['discovery']
    if discovery.get('schema_version') != 'discovery-1' or discovery.get('as_of') != as_of.isoformat() or discovery.get('external_writes') != 0 or discovery.get('promotion_allowed') is not False:
        raise ValueError('Discovery snapshot must be same-day and read-only')
    snapshot = payload['tracker']
    if snapshot.get('as_of') != as_of.isoformat():
        raise ValueError('Tracker snapshot must be same-day')
    records = []
    unusable_urls = 0
    for name in ('opportunities', 'inbox'):
        table = snapshot[name]
        rows = table['records']
        if table.get('complete') is not True or type(table.get('total')) is not int or table['total'] != len(rows) or len(rows) > 10000:
            raise ValueError('Incomplete or oversized tracker snapshot: ' + name)
        ids = set()
        for row in rows:
            rid = row['record_id']
            if not isinstance(rid, str) or not rid or rid in ids:
                raise ValueError('Missing/duplicate tracker ID')
            ids.add(rid)
            aliases = set()
            for u in row.get('urls', []):
                if u:
                    try:
                        aliases.add(url_alias(u))
                    except ValueError:
                        unusable_urls += 1
            records.append((name, row, source_key(row.get('source_identity')), aliases))
    matches = discovery['matches']
    if not isinstance(matches, list) or len(matches) > 100:
        raise ValueError('Review at most 100 discovery matches in one batch')
    evidence_by_url = payload.get('evidence_by_url', {})
    if not isinstance(evidence_by_url, dict):
        raise ValueError('Invalid evidence map')
    sources = discovery['sources']
    if not isinstance(sources, list) or not sources:
        raise ValueError('Discovery source coverage is required')
    coverage_complete = all(s.get('status') == 'retrieved' and s.get('snapshot_complete') is True for s in sources)
    profile = {'criteria': [{'id': k, 'weight': v} for k, v in WEIGHTS.items()]}
    results = []
    excluded = {norm(s) for s in payload.get('excluded_companies', [])}
    for match in matches:
        item = dict(match['opportunity'])
        if not any(s.get('provider') == match.get('provider') and s.get('board') == match.get('board') and s.get('region') == match.get('region') and s.get('status') == 'retrieved' and s.get('snapshot_complete') is True for s in sources):
            raise ValueError('Match lacks a completed source snapshot')
        url = item['official_url']
        alias = url_alias(url)
        key, _, fingerprint = identity(item)
        if match.get('canonical_key') != key or match.get('possible_duplicate_key') != fingerprint:
            raise ValueError('Discovery identity mismatch')
        posting = key if key and key.startswith('source:') else None
        intake = intake_key(item)
        same, possible = [], []
        for table, row, existing_posting, aliases in records:
            ref = {'table': table, 'record_id': row['record_id']}
            shared_url = alias in aliases
            if posting and existing_posting and posting == existing_posting:
                same.append(ref)
            elif shared_url and posting and existing_posting:
                possible.append(dict(ref, reason='conflicting_posting_ids'))
            elif shared_url and isinstance(alias, tuple):
                same.append(ref)
            elif shared_url:
                possible.append(dict(ref, reason='shared_url'))
            elif norm(item['company']) == norm(row.get('company') or '') and role_key(item['role']) == role_key(row.get('role') or ''):
                possible.append(dict(ref, reason='similar_company_role'))
            elif intake and intake_key(row) == intake:
                possible.append(dict(ref, reason='shared_intake'))
        supplied = evidence_by_url.get(url, {})
        if not isinstance(supplied, dict):
            raise ValueError('Invalid evidence')
        for obs in supplied.values():
            if obs is not None and (not isinstance(obs, dict) or type(obs.get('confidence')) not in (int,float) or not 0 <= obs['confidence'] <= 1):
                raise ValueError('Evidence requires confidence in [0,1]')
        item['evidence'] = supplied  # Never trust automatic discovery to award points.
        scored = review_batch({'schema_version': 'qualification-1', 'as_of': as_of.isoformat(), 'profile': profile, 'opportunities': [item]})
        if scored['errors']:
            raise ValueError('Qualification evidence invalid: ' + scored['errors'][0]['error'])
        score = scored['results'][0]
        for criterion in score['criteria']:
            if criterion['state'] == 'assessed':
                criterion['confidence'] = supplied[criterion['id']]['confidence']
        hold = ('excluded_company_review' if norm(item['company']) in excluded else
                'existing_canonical_record' if same else 'possible_duplicate_review' if possible else
                'possible_duplicate_review' if match.get('duplicate_review') != 'none' else
                'verify_official_evidence' if score['verification']['state'] != 'listed' else 'collect_evidence' if score['provisional'] else 'human_review_supplied_evidence')
        score['complete_score_tier'] = _tier(score['earned_points'], score['assessable_points'])
        results.append({'company': item['company'], 'role': item['role'], 'location': item['location'],
                        'official_url': url, 'existing_records': same, 'possible_records': possible,
                        'action': hold, 'score': score, 'promotion_allowed': False, 'human_review_required': True})
        records.append(('current_batch', dict(item, record_id=key or fingerprint), posting, {alias}))
    return {'schema_version': 'discovery-review-1', 'as_of': as_of.isoformat(), 'mode': 'read_only_review',
            'source_coverage_complete': coverage_complete, 'unusable_tracker_url_count': unusable_urls, 'tracker_counts': {name: snapshot[name]['total'] for name in ('opportunities','inbox')},
            'results': results, 'external_writes': 0, 'promotion_allowed': False, 'vacancy_closure_inferred': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(json.loads(args.input.read_text(encoding='utf-8-sig'))), indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
