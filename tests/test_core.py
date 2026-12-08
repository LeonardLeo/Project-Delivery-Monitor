import unittest,json
from monitor.core import connect,ingest,history,compare,report,extract,iso
from monitor.demo import populate
from monitor.acquire import records,project_ids
class CoreTests(unittest.TestCase):
    def setUp(self):self.db=connect(':memory:');populate(self.db)
    def tearDown(self):self.db.close()
    def test_history_disclosure(self):self.assertEqual(len(history(self.db,'DEMO-001','2025-09-10')),1)
    def test_comparison(self):
        a,b=history(self.db,'DEMO-001','2025-10-01');self.assertEqual([r['status'] for r in compare(a,b)],['changed','unchanged','changed','changed'])
    def test_source_quote(self):self.assertEqual(report(self.db,'DEMO-001-R1')['fields']['closing_date']['evidence'][0]['page'],1)
    def test_idempotent(self):populate(self.db);self.assertEqual(self.db.execute('SELECT count(*) FROM report').fetchone()[0],9)
    def test_conflict(self):
        r=report(self.db,'DEMO-001-R1');
        with self.assertRaises(ValueError):ingest(self.db,r['metadata'],['different'],b'different')
    def test_ambiguous(self):
        m={'id':'x','project':'DEMO-001','title':'x','doc_date':'2025-01-01','disclosed':None};ingest(self.db,m,['Current Closing Date: 2027-01-01\nCurrent Closing Date: 2028-01-01'],b'x')
        self.assertEqual(report(self.db,'x')['fields']['closing_date']['status'],'ambiguous');self.assertNotIn('x',[r['id'] for r in history(self.db,'DEMO-001','2030-01-01')])
    def test_no_guess(self):self.assertEqual(list(extract(['Current Closing Date 2027-01-01\nOverall Risk Rating: uncertain'])),[])
    def test_date(self):self.assertEqual(iso('30-Jun-2027'),'2027-06-30')
    def test_bad_date(self):
        with self.assertRaises(ValueError):iso('2027-02-30')
    def test_cross_project(self):
        with self.assertRaises(ValueError):compare(report(self.db,'DEMO-001-R1'),report(self.db,'DEMO-002-R1'))
    def test_api_record_shape(self):self.assertEqual(records({'documents':{'x':{'id':'x'},'facets':[]}},'documents'),[('x',{'id':'x'})])
    def test_exact_ids(self):self.assertEqual(project_ids([{'id':'P171767'},'P123456']),{'P171767','P123456'})

    def test_reverse_order(self):
        with self.assertRaises(ValueError):compare(report(self.db,'DEMO-001-R2'),report(self.db,'DEMO-001-R1'))
