import unittest
from monitor.narrative import extract,compare,wording_marks
class NarrativeTests(unittest.TestCase):
    def test_bounded_section_and_literal_change(self):
        a=extract(['4.1 Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.\n4.2 MPA Program Development Objective\nNot part of narrative.'])
        b=extract(['4.1 Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise. The next phase has begun.\n5. SYSTEMATIC OPERATIONS RISK-RATING TOOL'])
        self.assertEqual(a['status'],'resolved')
        self.assertEqual(compare(a,b)['changes'][0]['operation'],'insert')
        self.assertNotIn('Not part',a['sections'][0]['text'])
        self.assertEqual(compare(a,a)['status'],'unchanged wording')
    def test_no_unbounded_extraction(self):
        self.assertEqual(extract(['Implementation Status and Key Decisions\nUnbounded prose without a verified end.','More prose without a closing section.'])['status'],'unsupported')
        self.assertEqual(extract(['Results\nOrdinary text'])['status'],'unsupported')
    def test_duplicate_sections_are_ambiguous(self):
        p='Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.\nResults'
        self.assertEqual(extract([p,p])['status'],'ambiguous')

    def test_contiguous_cross_page_section(self):
        a=extract(['Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.\nPage 1 of 3','The World Bank\nThe next phase is underway.\nResults\nUnrelated results table.'])
        self.assertEqual(a['status'],'resolved')
        s=a['sections'][0]
        self.assertEqual(s['boundary_page'],2)
        self.assertEqual([f['page'] for f in s['fragments']],[1,2])
        self.assertNotIn('Page 1',s['text'])
        self.assertNotIn('Unrelated',s['text'])
        self.assertNotIn('The World Bank',s['text'])
    def test_cross_page_guards(self):
        start='Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.'
        self.assertEqual(extract([start,'','Results'])['status'],'unsupported')
        self.assertEqual(extract([start,'6. UNKNOWN SECTION\nResults'])['status'],'unsupported')
        self.assertEqual(extract([start,'Continuation one.','Continuation two.','Results'])['status'],'unsupported')

    def test_known_running_title_and_footer(self):
        a=extract(['Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.','Nigeria: Improved Child Survival Program (P123456)\nFor Official Use Only\n12/21/2023 Page 2 of 10\nThe next phase is underway.\nResults'],'P123456','Nigeria Improved Child Survival Program')
        self.assertEqual(a['status'],'resolved')
        text=a['sections'][0]['text']
        self.assertNotIn('P123456',text)
        self.assertNotIn('For Official Use Only',text)
        self.assertNotIn('Page 2',text)
        self.assertIn('The next phase is underway.',text)

    def test_word_highlights_reconstruct_both_passages(self):
        earlier='The date is June 2026. Risk is high.'
        later='The date is December 2026. Risk is moderate.'
        m=wording_marks(earlier,later)
        self.assertEqual(''.join(x['text'] for x in m['earlier']),earlier)
        self.assertEqual(''.join(x['text'] for x in m['later']),later)
        self.assertIn('June',[x['text'] for x in m['earlier'] if x['changed']])
        self.assertIn('December',[x['text'] for x in m['later'] if x['changed']])
        self.assertEqual(wording_marks('same','same')['earlier'],[{'text':'same','changed':False}])
        self.assertEqual(wording_marks('','new')['earlier'],[])
