import json,unittest,hashlib
from pathlib import Path
from beastbox.outer_choice import choose_outer_action
class OuterChoice(unittest.TestCase):
 def test_cross_runtime(self):
  fixture=json.loads((Path(__file__).parent/'fixtures/outer-choice-cross-runtime.json').read_text())
  self.assertEqual(len(fixture['rows']),96)
  for row in fixture['rows']:
   args=row['args'];r=choose_outer_action(**args)
   self.assertEqual(r['chosen'],row['chosen']);self.assertEqual(r['executed'],False)
   self.assertEqual([x['action'] for x in r['top']],row['top'])
   for k,v in row['scores'].items():
    if v is None:self.assertIsNone(r['scores'][k])
    else:self.assertAlmostEqual(v,r['scores'][k],places=12)
   for k,v in row['probabilities'].items():self.assertAlmostEqual(v,r['probabilities'][k],places=12)
   self.assertAlmostEqual(r['gate'],row['gate'],places=12)
 def test_absence(self):
  r=choose_outer_action(mode='idle',values={},capabilities={},seed='1'*64)
  self.assertEqual(r['chosen'],'rest');self.assertIsNone(r['gate']);self.assertFalse(any(r['mask'].values()))
  with self.assertRaises(ValueError):choose_outer_action(mode='idle',values={},capabilities={},seed='bad')
if __name__=='__main__':unittest.main()
