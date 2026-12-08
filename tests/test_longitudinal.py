import unittest
from monitor.longitudinal import build,date_state

def report(id,day,value,*,public=None,target='60',name='Indicator',unit='Percentage',code='IN1',obs='2025-01-01'):
    v={'baseline':'0','previous':None,'current':value,'target':target,'baseline_date':'2024-01-01',
       'previous_date':None,'current_date':obs,'target_date':'2026-01-01'}
    return {'id':id,'doc_date':day,'disclosed':public or day,'sha256':id*64,'url':'','loans':[],
            'indicators':[{'key':('PDO',name.casefold(),unit),'status':'resolved','value':v,
                           'evidence':[{'name':name,'source_indicator_id':code,'page':1,'quote':'source','quality_flags':[]}]}]}
class LongitudinalTests(unittest.TestCase):
    def test_same_observation_date_revision_and_changed_publication_code(self):
        a=report('a','2025-02-01','20')
        b=report('b','2025-03-01','22',code='IN2',target='70')
        rows=build({'id':'P1','reports':[a,b]},'2025-03-01')
        self.assertEqual(len(rows),1);r=rows[0]
        self.assertEqual(r['priority'],'investigate')
        self.assertIn('same observation date, revised value',r['flags'])
        self.assertIn('reported target changed',r['flags'])
        self.assertEqual(r['fields'][0]['delta'],'2')
        self.assertEqual(r['review_id'],build({'id':'P1','reports':[a,b]},'2025-04-01')[0]['review_id'])
    def test_disclosure_and_variant_conflict(self):
        a=report('a','2025-02-01','20')
        b=report('b','2025-03-01','22')
        c=report('c','2025-03-01','23',public='2025-04-01')
        self.assertEqual(build({'id':'P1','reports':[a,b,c]},'2025-03-01')[0]['status'],'changed')
        r=build({'id':'P1','reports':[a,b,c]},'2025-04-01')[0]
        self.assertEqual(r['status'],'unresolved');self.assertEqual(r['fields'],[])
    def test_absence_and_no_fuzzy_linkage(self):
        a=report('a','2025-02-01','20',code=None)
        b=report('b','2025-03-01','22',name='New indicator',code=None)
        rows=build({'id':'P1','reports':[a,b]},'2025-03-01')
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r['status']=='not comparable' and r['priority']=='coverage' for r in rows))
    def test_numeric_format_is_not_change(self):
        a=report('a','2025-02-01','20.0');b=report('b','2025-03-01','20.00')
        self.assertEqual(build({'id':'P1','reports':[a,b]},'2025-03-01'),[])
    def test_absent_in_one_variant_is_unresolved(self):
        a=report('a','2025-02-01','20')
        b=report('b','2025-02-01','20');b['indicators']=[]
        self.assertEqual(next(iter(date_state([a,b],'indicators').values()))['status'],'unresolved')

    def test_name_change_not_automatically_matched_even_with_same_code(self):
        a=report('a','2025-02-01','20')
        b=report('b','2025-03-01','22',name='Different indicator')
        rows=build({'id':'P1','reports':[a,b]},'2025-03-01')
        self.assertTrue(all(r['status']=='not comparable' for r in rows))
    def test_decorative_bullet_and_continuity(self):
        a=report('a','2025-02-01','20',name='\uf079Indicator',code='IN1')
        b=report('b','2025-03-01','22',code='IN2')
        b['indicators'][0]['value'].update(previous='20.00',previous_date='2025-01-01')
        rows=build({'id':'P1','reports':[a,b]},'2025-03-01')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['continuity'],'confirmed')
        self.assertEqual(rows[0]['earlier']['sources'][0]['evidence'][0]['source_indicator_id'],'IN1')
