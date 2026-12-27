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
