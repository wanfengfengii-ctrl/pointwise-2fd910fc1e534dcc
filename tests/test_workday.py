import json
import unittest

from tests.fixtures import Theatre


class WorkdayTests(unittest.TestCase):
    def test_evening_handoff(self):
        t = Theatre(self)
        old = t.audit('original')
        sheet = t.freeze()
        self.assertEqual(t.open()['status'], 'open')
        t.delivery.hold('after', 'row', 'evening', 'entry', 1)
        self.assertEqual(t.issue('entry', 1)['status'], 'pending')
        entry = t.read('issue', 'entry')['receipts'][0]
        t.issue('standby', 2)
        t.audit('revised', 'new')
        t.delivery.hold('after', 'step', 'evening', 'swap', 0)
        self.assertEqual(t.change()['status'], 'pending')
        t.issue('signal', 4)
        t.reopen()
        changed = t.change()
        self.assertEqual(changed['status'], 'completed')
        trace = t.read('steps', 'swap')['steps']
        self.assertTrue(trace)
        t.issue('updated', 3)
        self.assertEqual(t.issue('gap', 5)['status'], 'empty')
        t.delivery.hold('before', 'row', 'evening', 'not-shown', 1)
        self.assertEqual(t.issue('not-shown', 6)['status'], 'pending')
        report = t.close()
        t.reopen()
        self.assertEqual(t.report(), report)
        visible = [[row['pixels'][0] for row in step['snapshot']['rows'][:2]] for step in trace]
        expected_display = [['10', '01'], ['01', '10']]
        self.assertTrue(all(pixels == expected_display for pixels in visible))
        expected = {'coverage': [['甲', 0], ['乙', 1], ['甲', 0], ['B', None], ['甲', 0]],
                    'final_slots': [['01', '10'], ['10', '01'], None],
                    'entry': {'seq': 1, 'pixels': [['10', '01']]},
                    'visible_at_each_step': expected_display}
        actual = {'coverage': [[record['use']['char'], record['slot']] for record in old['coverage']],
                  'final_slots': changed['slots'], 'entry': {'seq': entry['seq'], 'pixels': entry['pixels']},
                  'visible_at_each_step': visible[0]}
        downstream_expected = {'actual': [[1, 'entry', 'original'], [2, 'standby', 'original'],
                                          [3, 'signal', 'original'], [4, 'updated', 'revised']],
                               'not_displayed': [['not-shown', 1]]}
        downstream_actual = {'actual': [[item['seq'], item['issue'], item['font']] for item in report['actual']],
                             'not_displayed': [[item['issue'], item['row']] for item in report['exceptions']]}
        self.assertEqual(actual, expected)
        self.assertEqual(downstream_actual, downstream_expected)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v8',
            'input': {'program': sheet['program'], 'sheet': t.sample['sheet'], 'profile': t.sample['profile'],
                      'old': t.sample['old'], 'new': t.sample['new'],
                      'delivery': ['entry:after', 'swap/0:after', 'not-shown:before']},
            'expected': expected, 'actual': actual, 'downstream_expected': downstream_expected,
            'downstream_actual': downstream_actual,
            'code_paths': ['program/freeze.py', 'fonts/coverage.py', 'control/dispatch.py',
                           'screen/changes.py', 'screen/snapshots.py', 'closeout/reconcile.py', 'closeout/seal.py'],
            'oracle': '按样例手算字符槽和逐格点阵。按已实际投递的四笔刷行手列原序和各自字库。扣留在投递前的收尾行单列。',
        }, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
