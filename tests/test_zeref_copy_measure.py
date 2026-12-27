import datetime as dt
from types import SimpleNamespace
import unittest

from scripts.zeref_copy_measure import replay_condition, paired_copy_probe
from scripts.zeref_served_shape import (build_talk_copy_rows, load_forbidden_texts,
                                        render_prompt, score_talk_copy_reply)
from scripts.zeref_talk_github import senses_for_turn


class CopyMeasure(unittest.TestCase):
    def test_published_replay(self):
        values, proof = replay_condition()
        self.assertEqual(proof['mask_count'], 62)
        self.assertEqual(proof['vector_sha256'],
                         '1ec3c49b54bbac3c167c0e18e70833fd9e7d9ce60579edda3c017fdf33a10513')
        self.assertEqual(values[59], 0)
        self.assertEqual(sum(bool(v) for v in values[18:54]), 36)

    def test_controls_do_not_inflate_positive_hits(self):
        calls = []
        class Recorder:
            model = SimpleNamespace(cond_width=62, config=SimpleNamespace(cond54=True))
            def complete(self, prompt, **kwargs):
                calls.append((prompt, kwargs))
                return "I do not know."
        result = paired_copy_probe(Recorder(), (0.6, 0.1))
        self.assertGreater(result['controls']['hits'], 0)
        self.assertEqual(result['positive']['hits'], 0)
        self.assertEqual(result['conditioned']['positive']['hits'], 0)
        self.assertEqual(result['conditioned']['positive']['draws'], 18)
        self.assertEqual(len(calls), 64)
        for (q1,a), (q2,b) in zip(calls[:24], calls[24:48]):
            self.assertEqual(q1,q2)
            self.assertEqual(b.pop('condition54'), replay_condition()[0])
            self.assertEqual(a,b)
        self.assertFalse(score_talk_copy_reply({'expected':['simulated']},'unsimulated'))
        self.assertFalse(score_talk_copy_reply({'expected':['fir']},'first'))

    def test_unique_examples_and_label_counterfactuals(self):
        rows = build_talk_copy_rows(load_forbidden_texts())
        keys = [render_prompt(r['messages']) for r in rows]
        self.assertEqual(len(keys), len(set(keys)))
        labels = {}
        for row in rows:
            if row['copy_kind'] == 'senses':
                labels.setdefault(row['user'], set()).add(row['expected'])
        self.assertGreater(len(labels), 1)
        for actual in labels.values():
            self.assertEqual(actual, {'MEASURED','DERIVED','SIMULATED','CARRIED'})

    def test_live_measurement_requires_opt_in_and_original_clock(self):
        now = 1798354210.
        record = {'generated_at_utc':dt.datetime.fromtimestamp(now-20, dt.timezone.utc).isoformat(),
                  'onyxx_sensors':{'optin':{'sight':True},'inbox_age_s':880.,
                                   'sight':{'brightness':0.,'label':'MEASURED'}},
                  'sensor_simulation':{'values':{'light_flux':.4}}}
        self.assertEqual(senses_for_turn(record,now=now)['label'],'MEASURED')
        for clock in [now+.01,now-21]:
            self.assertNotIn('MEASURED',senses_for_turn(record,now=clock)['labels'])
        del record['onyxx_sensors']['inbox_age_s']
        self.assertNotIn('MEASURED',senses_for_turn(record,now=now)['labels'])
        record['sensor_simulation']['device_measurements'] = True
        self.assertIsNone(senses_for_turn(record,now=now))
