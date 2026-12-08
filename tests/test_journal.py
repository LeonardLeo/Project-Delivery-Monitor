import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from monitor.journal import Journal,Conflict
class JournalTests(unittest.TestCase):
    def test_persist_append_and_conflict(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'journal.sqlite';key='a'*64
            j=Journal(p)
            self.assertEqual(j.get(key)['current']['revision'],0)
            j.save(key,'investigate','Inspect dates',0)
            with self.assertRaises(Conflict):j.save(key,'pending','',0)
            with self.assertRaises(ValueError):j.save(key,'reviewed','',1)
            j.save(key,'reviewed','Source reviewed',1)
            d=Journal(p).get(key)
            self.assertEqual(d['current']['revision'],2)
            self.assertEqual(len(d['history']),2)
            self.assertEqual(d['history'][0]['note'],'Inspect dates')
            self.assertEqual(j.get('b'*64)['history'],[])
