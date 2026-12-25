import unittest
from airtable_readonly import Client, check, GateError, SCOPES, TABLES
from executive_preview import FIELD_TYPES

BASE = "app" + "A"*14
class FakeClient:
    def __init__(self):
        self.calls = []
        self.scopes = sorted(SCOPES)
        self.pat_id = "pat" + "C"*14
        self.bases = [{"id": BASE}]
        self.fields = [{"id":"fld"+"A"*14,"name":"Example","type":"singleLineText"}]
    def get(self,path,query=()):
        self.calls.append((path,list(query)))
        if path.endswith("/whoami"):
            return {"scopes":self.scopes} if self.scopes is not None else {"id":"usr"+"D"*14}
        if path.endswith("/bases"): return {"bases":self.bases}
        if path.endswith("/tables"):
            return {"tables":[{"name":name,"id":"tbl"+str(i)*14,
                "primaryFieldId":self.fields[0]["id"],"fields":self.fields+
                [{"name":k,"type":v} for k,v in FIELD_TYPES.items()] if name=="Opportunities" else self.fields}
                for i,name in enumerate(TABLES)]}
        return {"records":[{"id":"fictional","fields":{"Example":"never returned"}}]}
    def matches_pat_id(self, confirmed_pat_id):
        return self.pat_id == confirmed_pat_id

class ReadonlyTests(unittest.TestCase):
    def test_token_id_comparison_uses_exact_prefix(self):
        pat_id = "pat" + "C"*14
        client = Client(pat_id + ".fictional")
        self.assertTrue(client.matches_pat_id(pat_id))
        self.assertFalse(client.matches_pat_id("pat"+"E"*14))
        self.assertFalse(client.matches_pat_id(pat_id+".fictional"))
        self.assertFalse(Client(pat_id).matches_pat_id(pat_id))
    def test_counts_only(self):
        c=FakeClient()
        result=check(c,BASE)
        self.assertEqual(result["table_probe_counts"],{name:1 for name in TABLES})
        self.assertEqual(result["external_writes"],0)
        self.assertNotIn("never returned", str(result))
        self.assertEqual([p for p,_ in c.calls[-3:]],
                         ["/v0/"+BASE+"/tbl"+str(i)*14 for i in range(3)])
        self.assertTrue(all(("maxRecords","1") in q for _,q in c.calls[-3:]))
    def test_write_scope_fails_closed(self):
        c=FakeClient()
        c.scopes.append("data.records:write")
        with self.assertRaises(GateError): check(c,BASE)
        self.assertEqual(len(c.calls),1)
    def test_other_base_fails_closed(self):
        c=FakeClient()
        c.bases.append({"id":"app"+"B"*14})
        with self.assertRaises(GateError): check(c,BASE)
        self.assertEqual(len(c.calls),2)
    def test_pat_without_scopes_requires_confirmed_id(self):
        c=FakeClient(); c.scopes=None
        with self.assertRaises(GateError): check(c,BASE)
        self.assertEqual(len(c.calls),1)
    def test_pat_without_scopes_with_confirmed_id(self):
        c=FakeClient(); c.scopes=None
        result=check(c,BASE,c.pat_id)
        self.assertEqual(result["scope_verification_source"],"builder_hub_confirmed_pat_id")
        self.assertEqual(result["external_writes"],0)
    def test_pat_wrong_id_fails(self):
        c=FakeClient(); c.scopes=None
        with self.assertRaises(GateError): check(c,BASE,"pat"+"E"*14)
        self.assertEqual(len(c.calls),1)
    def test_reported_write_scope_never_overridden(self):
        c=FakeClient(); c.scopes.append("data.records:write")
        with self.assertRaises(GateError): check(c,BASE,c.pat_id)
        self.assertEqual(len(c.calls),1)
