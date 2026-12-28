import copy
import unittest
from discovery_review import review, url_alias
from qualification import identity


def fixture():
    job = {'company': 'Fictional Labs', 'role': 'RVP, Enterprise Sales', 'location': 'London',
           'official_url': 'https://jobs.ashbyhq.com/Fictional.Labs/job-one',
           'verification': {'state':'listed','checked_on':'2026-01-01','source_url':'https://api.ashbyhq.com/posting-api/job-board/Fictional.Labs'}}
    k, u, p = identity(job)
    return {'schema_version':'discovery-review-1', 'as_of':'2026-01-01',
            'discovery':{'schema_version':'discovery-1','as_of':'2026-01-01','external_writes':0,'promotion_allowed':False,
                         'sources':[{'provider':'ashby','board':'Fictional.Labs','region':'global','status':'retrieved','snapshot_complete':True}],
                         'matches':[{'opportunity':job,'provider':'ashby','board':'Fictional.Labs','region':'global','canonical_key':k,'url_key':u,'possible_duplicate_key':p,'duplicate_review':'none'}]},
            'tracker':{'as_of':'2026-01-01','opportunities':{'complete':True,'total':0,'records':[]},'inbox':{'complete':True,'total':0,'records':[]}}}


def with_posting(match, requisition_id, url):
    match = copy.deepcopy(match)
    job = match['opportunity']
    job['source_identity'] = {'provider': 'ashby', 'board': 'Fictional.Labs',
                              'requisition_id': requisition_id}
    job['official_url'] = url
    match['canonical_key'], match['url_key'], match['possible_duplicate_key'] = identity(job)
    return match


class DiscoveryReviewTests(unittest.TestCase):
    def test_unknown_unscored(self):
        r=review(fixture())['results'][0]
        self.assertEqual(r['score']['assessable_points'],0)
        self.assertIsNone(r['score']['complete_score_tier'])
        self.assertFalse(r['promotion_allowed'])

    def test_aliases(self):
        self.assertEqual(url_alias('https://jobs.ashbyhq.com/Fictional.Labs/job-one/'),url_alias('https://jobs.ashbyhq.com/fictional.labs/job-one?utm_source=test'))
        self.assertEqual(url_alias('https://jobs.ashbyhq.com/Fictional.Labs/job-one/apply'),url_alias('https://jobs.ashbyhq.com/fictional.labs/job-one'))
        self.assertNotEqual(url_alias('https://jobs.ashbyhq.com/fictional.labs/job-one'),url_alias('https://jobs.ashbyhq.com/fictional.labs/job-two'))

    def test_posting_alias_preserves_selectors(self):
        for url in ('https://jobs.ashbyhq.com/fictional.labs/job-one',
                    'https://job-boards.greenhouse.io/fictional/jobs/123',
                    'https://example.org/careers'):
            with self.subTest(url=url):
                self.assertNotEqual(url_alias(url + '?req=101'), url_alias(url + '?req=202'))
                self.assertNotEqual(url_alias(url + '#req-101'), url_alias(url + '#req-202'))
        self.assertNotEqual(url_alias('https://jobs.ashbyhq.com:444/fictional.labs/job-one'),
                            url_alias('https://jobs.ashbyhq.com/fictional.labs/job-one'))

    def test_distinct_posting_ids_sharing_a_url_within_batch_have_no_exact_match(self):
        for url in ('https://example.org/careers', 'https://jobs.ashbyhq.com/fictional.labs/job-one'):
            for first, second in (('101', '202'), ('202', '101')):
                with self.subTest(url=url, first=first):
                    payload = fixture()
                    matches = payload['discovery']['matches']
                    matches[:] = [with_posting(matches[0], req, url) for req in (first, second)]
                    result = review(payload)
                    self.assertEqual(result['external_writes'], 0)
                    self.assertEqual(len(result['results']), 2)
                    row = result['results'][1]
                    self.assertEqual(row['action'], 'possible_duplicate_review')
                    self.assertEqual(row['existing_records'], [])
                    self.assertEqual(row['possible_records'], [{
                        'table': 'current_batch', 'record_id': matches[0]['canonical_key'],
                        'reason': 'conflicting_posting_ids',
                    }])

    def test_tracker_posting_identity_takes_precedence_over_url(self):
        url = 'https://jobs.ashbyhq.com/fictional.labs/job-one'
        for tracker_id, tracker_url, expected in (
            ('101', 'https://example.org/changed-posting-url', 'existing_canonical_record'),
            ('202', url, 'possible_duplicate_review'),
        ):
            with self.subTest(tracker_id=tracker_id):
                payload = fixture()
                matches = payload['discovery']['matches']
                matches[0] = with_posting(matches[0], '101', url)
                payload['tracker']['opportunities'] = {
                    'complete': True, 'total': 1, 'records': [{
                        'record_id': 'old', 'urls': [tracker_url],
                        'source_identity': {'provider': 'ASHBY', 'board': 'fictional.labs',
                                            'requisition_id': tracker_id},
                    }],
                }
                row = review(payload)['results'][0]
                self.assertEqual(row['action'], expected)
                if tracker_id == '101':
                    self.assertEqual(row['existing_records'], [{'table': 'opportunities', 'record_id': 'old'}])
                else:
                    self.assertEqual(row['existing_records'], [])
                    self.assertEqual(row['possible_records'][0]['reason'], 'conflicting_posting_ids')

    def test_shared_generic_url_alone_is_only_a_comparison(self):
        payload = fixture()
        url = 'https://example.org/careers'
        matches = payload['discovery']['matches']
        matches[0] = with_posting(matches[0], '101', url)
        payload['tracker']['inbox'] = {'complete': True, 'total': 1, 'records': [
            {'record_id': 'old', 'urls': [url]},
        ]}
        row = review(payload)['results'][0]
        self.assertEqual(row['action'], 'possible_duplicate_review')
        self.assertEqual(row['existing_records'], [])
        self.assertEqual(row['possible_records'], [{'table': 'inbox', 'record_id': 'old', 'reason': 'shared_url'}])

    def test_different_query_selected_postings_are_not_exact_matches(self):
        payload = fixture()
        url = 'https://jobs.ashbyhq.com/fictional.labs/job-one'
        matches = payload['discovery']['matches']
        matches[0] = with_posting(matches[0], '202', url + '?req=202')
        payload['tracker']['inbox'] = {'complete': True, 'total': 1, 'records': [
            {'record_id': 'old', 'urls': [url + '?req=101']},
        ]}
        row = review(payload)['results'][0]
        self.assertEqual(row['action'], 'collect_evidence')
        self.assertEqual(row['existing_records'], [])

    def test_holds_possible_duplicate(self):
        d=fixture(); d['tracker']['opportunities']={'complete':True,'total':1,'records':[{'record_id':'fictional1','company':'Fictional Labs','role':'Regional Vice President of Enterprise Sales','location':'London','urls':['https://jobs.ashbyhq.com/fictional.labs/job-two']}]}
        self.assertEqual(review(d)['results'][0]['action'],'possible_duplicate_review')

    def test_exact_and_history(self):
        d=fixture(); d['tracker']['inbox']={'complete':True,'total':1,'records':[{'record_id':'fictional2','company':'Fictional Labs','role':'Other title','location':'Other location','urls':['https://jobs.ashbyhq.com/fictional.labs/job-one/']}]}
        self.assertEqual(review(d)['results'][0]['action'],'existing_canonical_record')

    def test_incomplete_tracker_fails(self):
        d=fixture(); d['tracker']['inbox']['total']=1
        with self.assertRaises(ValueError): review(d)

    def test_no_source_fails(self):
        d=fixture(); d['discovery']['sources'][0]['snapshot_complete']=False
        with self.assertRaises(ValueError): review(d)

    def test_partial_evidence(self):
        d=fixture(); u=d['discovery']['matches'][0]['opportunity']['official_url']
        d['evidence_by_url']={u:{'location':{'points':5,'observed_on':'2026-01-01','reference':'fictional source','reason':'fictional match','confidence':1}}}
        s=review(d)['results'][0]['score']; self.assertEqual((s['earned_points'],s['assessable_points'],s['known_data_fit_percent']),(5,5,100)); self.assertIsNone(s['complete_score_tier'])

    def test_invalid_confidence_rejected(self):
        d=fixture(); u=d['discovery']['matches'][0]['opportunity']['official_url']; d['evidence_by_url']={u:{'location':{'confidence':2}}}
        with self.assertRaises(ValueError): review(d)

    def test_excluded_hold(self):
        d=fixture(); d['excluded_companies']=['Fictional Labs']; self.assertEqual(review(d)['results'][0]['action'],'excluded_company_review')


if __name__ == '__main__': unittest.main()
