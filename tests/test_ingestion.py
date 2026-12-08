import unittest
from monitor.core import extract,connect,ingest,report
from monitor.acquire import records,secure_url,availability

class ExtractionTests(unittest.TestCase):
    def test_current_column(self):
        text='3. OVERALL RATINGS\nName\nPrevious\nCurrent\nProgress towards achievement of PDO\n\uf06cModerately Satisfactory\n\uf06cSatisfactory\nOverall Implementation Progress (IP)  Moderately Unsatisfactory   Moderately Satisfactory\nOverall Risk Rating\nSubstantial\nHigh\n4. KEY ISSUES'
        fields={r['field']:r['value'] for r in extract([text])}
        self.assertEqual(fields,{'objective_rating':'Satisfactory','implementation_rating':'Moderately Satisfactory','risk_rating':'High'})
    def test_header_and_field_domains(self):
        self.assertEqual(list(extract(['Overall Risk Rating: Satisfactory\nOverall Implementation Progress (IP): High'])),[])
        self.assertEqual(list(extract(['3. OVERALL RATINGS\nName Current Previous\nOverall Risk Rating\nHigh\nLow'])),[])
        self.assertEqual(list(extract(['3. OVERALL RATINGS\nName Previous Current\nOverall Risk Rating\nHigh\n4. KEY ISSUES\nLow'])),[])
    def test_facets_and_urls(self):
        self.assertEqual(records({'documents':{'D1':{},'facets':{}}},'documents'),[('D1',{})])
        self.assertEqual(secure_url('http://documents.worldbank.org/a.pdf'),'https://documents.worldbank.org/a.pdf')
        for u in ('https://worldbank.org.evil.test/a','https://user@documents.worldbank.org/a','http://evil.test/a','https://documents.worldbank.org:444/a'):
            with self.assertRaises(ValueError):secure_url(u)
    def test_dates(self):
        self.assertEqual(availability({'disclosure_date':'2025-01-01','publishtoextweb_dt':'2025-01-04'})[0],'2025-01-04')
        self.assertEqual(availability({})[0],None)
    def test_query_provenance_can_change_without_replacing_source(self):
        db=connect(':memory:')
        m={'id':'a','project':'P123456','title':'Report','doc_date':'2025-01-01','disclosed':'2025-01-02','catalogue_sha256':'a'}
        self.assertTrue(ingest(db,m,['Overall Risk Rating: High'],b'pdf'))
        self.assertFalse(ingest(db,dict(m,catalogue_sha256='b'),['Overall Risk Rating: High'],b'pdf'))
        self.assertEqual(report(db,'a')['catalogue_observations'],2)
        with self.assertRaises(ValueError):ingest(db,dict(m,disclosed='2025-01-03'),['x'],b'pdf')
        db.close()

    def test_planned_operation_closing_not_actual_or_loan(self):
        layout='8. KEY DATES\nKey Events                           Planned               Actual\nOperation Closing/Cancellation       31-Dec-2026           01-Jan-2027\n9. RESTRUCTURING HISTORY'
        rows=list(extract([''],[layout]))
        self.assertEqual([(r['field'],r['value']) for r in rows],[('closing_date','2026-12-31')])
        actual_only='8. KEY DATES\nKey Events                           Planned               Actual\nOperation Closing/Cancellation                             01-Jan-2027'
        self.assertEqual(list(extract([''],[actual_only])),[])
        self.assertEqual(list(extract(['Loan/Credit/TF Orig. Closing Rev. Closing\nIDA-1 30-Jun-2026 31-Dec-2026'])),[])

    def test_legacy_closing_cover_page(self):
        row='Original Closing Date: 31-Dec-2025           Revised Closing Date: 31-Dec-2026'
        self.assertEqual([(x['value'],x['page']) for x in extract([''],[row])],[('2026-12-31',1)])
        self.assertEqual(list(extract(['',''],['',row])),[])
    def test_continued_layout_ratings(self):
        header='Name'.ljust(88)+'Previous Rating'.ljust(48)+'Current Rating'
        first='3. OVERALL RATINGS\n'+header
        row='Overall Risk Rating'.ljust(88)+'--'.ljust(48)+'High'
        rows=list(extract(['',''],[first,row]))
        self.assertIn(('risk_rating','High',2),[(x['field'],x['value'],x['page']) for x in rows])
        self.assertEqual(list(extract(['',''],[first,'4. KEY ISSUES\n'+row])),[])
    def test_continued_closing_table(self):
        header='Key Events'.ljust(50)+'Planned'.ljust(25)+'Actual'
        first='8. KEY DATES\n'+header
        row='Operation Closing/Cancellation'.ljust(50)+'31-Dec-2027'
        rows=list(extract(['',''],[first,row]))
        self.assertIn(('closing_date','2027-12-31',2),[(x['field'],x['value'],x['page']) for x in rows])
        self.assertEqual(list(extract(['',''],[first,'9. RESTRUCTURING HISTORY\n'+row])),[])
        actual='Operation Closing/Cancellation'.ljust(75)+'01-Jan-2028'
        self.assertEqual(list(extract(['',''],[first,actual])),[])
