import unittest
from monitor.core import connect,ingest
from monitor.retrieval import pages,metrics
from monitor.corpus import audit

class RetrievalTests(unittest.TestCase):
    def test_scope_and_duplicate_inventory(self):
        db=connect(':memory:')
        for ident,project,doc,disclosed in [('a','P123456','2025-01-01','2025-01-02'),('b','P123456','2025-01-01','2025-01-03'),('c','P123456','2025-02-01',None),('d','P654321','2025-01-01','2025-01-02')]:
            ingest(db,{'id':ident,'project':project,'title':ident,'doc_date':doc,'disclosed':disclosed},['Report content',''],b'pdf')
        self.assertEqual([r['doc_id'] for r in pages(db,'P123456','2025-01-02')],['a:1'])
        self.assertEqual([r['doc_id'] for r in pages(db,'P123456','2025-01-04','b')],['b:1'])
        self.assertEqual(pages(db,'P123456','2025-01-04','d'),[])
        p=audit(db)['projects'][0]
        self.assertEqual(len(p['same_date_groups']),1)
        self.assertEqual(p['same_date_groups'][0]['distinct_pdf_hashes'],1)
        db.close()
    def test_metrics(self):
        self.assertEqual(metrics([{'page_id':'a'},{'page_id':'b'}],{'b','c'}),{'hit_at_5':1.,'mrr_at_5':.5,'recall_at_5':.5})
