import unittest
from monitor.delivery import finance,indicators,milestones,group_rows,FIN_FIELDS

class DeliveryTests(unittest.TestCase):
    def test_finance_preserves_source_percentage(self):
        header='Loan/Credit/TF Status Original Revised Cancelled Disbursed Undisbursed % Disbursed'
        row='IDA-69840 Effective 50.00 49.31 0.00 28.33 19.37 59.39%'
        self.assertEqual(list(finance([row])),[])
        rows=list(finance([header+'\n'+row+'\n7.3 Key Dates (by loan)\n'+row]))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['published_percent'],'59.39')
        self.assertEqual(rows[0]['revised'],'49.31')
    def test_numeric_indicator_and_bounds(self):
        header='6.1 PDO Indicators by PDO Outcomes\nBaseline Actual (Previous) Actual (Current) Closing Period\n'
        row='People receiving services (Number)       0.00 May/2021 1,733,253 01-Oct-2024 2,433,714 30-Jun-2025 6,418,251.00 Jun/2026'
        rows=list(indicators([header+row]))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['current'],'2433714')
        self.assertEqual(rows[0]['target_date'],'2026-06')
        self.assertEqual(list(indicators([row])),[])
        self.assertEqual(list(indicators([header+row.replace('30-Jun-2025','')])),[])
        p=row.replace('(Number)','(Percentage)')
        self.assertTrue(list(indicators([header+p]))[0]['quality_flags'])
    def test_wrapped_label(self):
        prefix='People receiving'.ljust(35)
        row=prefix+'0 May/2021 1 01-Oct-2024 2 30-Jun-2025 3 Jun/2026'
        text='6.1 PDO Indicators by PDO Outcomes\nBaseline Actual (Previous) Actual (Current) Closing Period\n'+row+'\nhealth services (Number)'
        self.assertEqual(list(indicators([text]))[0]['name'],'People receiving health services')
    def test_conflicting_publication_variants(self):
        def r(id,day,public,closing):
            return {'id':id,'doc_date':day,'disclosed':public,'fingerprint':'abc','url':'','fields':{'closing_date':{'status':'resolved','value':closing,'evidence':[]}}}
        rows=[r('a','2025-01-01','2025-01-02','2026-06-30'),r('b','2025-02-01','2025-02-01','2026-12-31'),r('c','2025-02-01','2025-02-05','2027-06-30'),r('d','2025-03-01',None,'2028-01-01')]
        self.assertEqual(milestones(rows,'2025-02-03')['net_days'],184)
        result=milestones(rows,'2025-02-06')
        self.assertIsNone(result['net_days'])
        self.assertEqual(result['transitions'][0]['status'],'unresolved')
        self.assertEqual(result['available_reports'],3)
    def test_ambiguous_loan(self):
        header='Loan/Credit/TF Status Original Revised Cancelled Disbursed Undisbursed % Disbursed'
        row='IDA-1 Effective 5 5 0 2 3 40%'
        rows=list(finance([header+'\n'+row+'\n'+row.replace('40%','41%')]))
        self.assertEqual(group_rows(rows,lambda r:r['loan'],FIN_FIELDS)[0]['status'],'ambiguous')
