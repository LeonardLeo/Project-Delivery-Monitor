import unittest
from monitor.narrative import extract,compare
class NarrativeTests(unittest.TestCase):
    def test_bounded_section_and_literal_change(self):
        a=extract(['4.1 Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.\n4.2 MPA Program Development Objective\nNot part of narrative.'])
        b=extract(['4.1 Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise. The next phase has begun.\n5. SYSTEMATIC OPERATIONS RISK-RATING TOOL'])
        self.assertEqual(a['status'],'resolved')
        self.assertEqual(compare(a,b)['changes'][0]['operation'],'insert')
        self.assertNotIn('Not part',a['sections'][0]['text'])
        self.assertEqual(compare(a,a)['status'],'unchanged wording')
    def test_no_unbounded_or_cross_page_extraction(self):
        self.assertEqual(extract(['Implementation Status and Key Decisions\nUnbounded prose without a verified end.','Results'])['status'],'unsupported')
        self.assertEqual(extract(['Results\nOrdinary text'])['status'],'unsupported')
    def test_duplicate_sections_are_ambiguous(self):
        p='Implementation Status and Key Decisions\nThe project has completed the initial procurement exercise.\nResults'
        self.assertEqual(extract([p,p])['status'],'ambiguous')
