import unittest
from monitor.delivery import finance,indicators,milestones,group_rows,FIN_FIELDS,legacy_finance,legacy_indicators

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

    def test_legacy_finance_currency_and_project(self):
        header='Project Loan/Credit/TF Status Currency Original Revised Cancelled Disbursed Undisbursed % Disbursed'
        row='P167156 IDA-65390 Not Effective USD 650.00 650.00 0.00 0.00 640.10 0%'
        r=list(legacy_finance([header+'\n'+row],'P167156'))[0]
        self.assertEqual(r['amount_unit'],'USD; scale as printed')
        self.assertEqual(r['undisbursed'],'640.10')
        self.assertEqual(list(legacy_finance([header+'\n'+row],'P123456')),[])
        r=list(legacy_finance([header+'\n'+row.replace('Not Effective','Not\nEffective')],'P167156'))[0]
        self.assertEqual(r['loan_status'],'Not Effective')
    def test_legacy_value_and_date_rows(self):
        text='PDO Indicators by Objectives / Outcomes\nIN00854157\n►Children sleeping under nets (Percentage, Custom)\nBaseline Actual (Previous) Actual (Current) End Target\nValue 28.50 -- 28.50 41.00\nDate 31-Dec-2019 -- 04-Jun-2020 31-Dec-2025'
        r=list(legacy_indicators([text]))[0]
        self.assertEqual(r['current'],'28.50')
        self.assertIsNone(r['previous'])
        self.assertIsNone(r['previous_date'])
        self.assertEqual(r['current_date'],'2020-06-04')
        self.assertEqual(r['source_indicator_id'],'IN00854157')
        no_dates=text.split('\nDate')[0]
        self.assertIsNone(list(legacy_indicators([no_dates]))[0]['current_date'])
        self.assertEqual(list(legacy_indicators([text.replace('End Target','Other')])),[])

    def test_details_invokes_legacy_parsers(self):
        from monitor.core import connect,ingest,report
        from monitor.delivery import details
        db=connect(':memory:')
        layout='PDO Indicators by Objectives / Outcomes\nIN00854157\n►Children sleeping under nets (Percentage, Custom)\nBaseline Actual (Previous) Actual (Current) End Target\nValue 28.50 -- 28.50 41.00\nDate 31-Dec-2019 -- 04-Jun-2020 31-Dec-2025\nData on Financial Performance\nProject Loan/Credit/TF Status Currency Original Revised Cancelled Disbursed Undisbursed % Disbursed\nP167156 IDA-65390 Not USD 650.00 650.00 0.00 0.00 640.10 0%\nEffective'
        ingest(db,{'id':'test','project':'P167156','title':'Report','doc_date':'2020-06-04','disclosed':'2020-06-05'},[layout],b'test',[layout])
        result=details(db,report(db,'test'))
        self.assertEqual(len(result['loans']),1)
        self.assertEqual(result['loans'][0]['value']['loan_status'],'Not Effective')
        self.assertEqual(len(result['indicators']),1)
        self.assertIsNone(result['indicators'][0]['value']['previous'])
        db.close()
