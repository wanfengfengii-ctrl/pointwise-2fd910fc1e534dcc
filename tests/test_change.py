import unittest

from tests.fixtures import Theatre


class ChangeTests(unittest.TestCase):
    def stage_swap(self, slots=3):
        t = Theatre(self)
        t.prepare(slots)
        t.audit('revised', 'new')
        first = t.issue('entry', 1)
        t.issue('standby', 2)
        return t, first

    def assert_two_visible(self, snapshot):
        self.assertEqual([(row['row'], row['text'], row['pixels']) for row in snapshot['rows'][:2]], [
            (1, '甲', [['10', '01']]), (2, '乙', [['01', '10']]),
        ])

    def test_visible_swap(self):
        t, first = self.stage_swap()
        result = t.change()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['slots'], [['01', '10'], ['10', '01'], None])
        trace = t.read('steps', 'swap')['steps']
        self.assertGreaterEqual(len(trace), 6)
        self.assertEqual([step['index'] for step in trace], list(range(len(trace))))
        preceding = {'slots': [['10', '01'], ['01', '10'], None], 'rows': [
            {'row': 1, 'refs': [0]}, {'row': 2, 'refs': [1]},
        ]}
        for step in trace:
            actual = step['snapshot']
            self.assert_two_visible(actual)
            before = {row['row']: row['refs'] for row in preceding['rows']}
            after = {row['row']: row['refs'] for row in actual['rows']}
            slot_edits = sum(left != right for left, right in zip(preceding['slots'], actual['slots'], strict=True))
            row_edits = sum(before[row] != after[row] for row in before)
            self.assertEqual(slot_edits + row_edits, 1)
            preceding = actual
        self.assertEqual(t.read('snapshot')['slots'], result['slots'])
        self.assertEqual([row['refs'] for row in t.read('snapshot')['rows']], [[1], [0]])
        self.assertEqual(t.issue('entry', 1), first)
        fresh = t.issue('fresh', 3)['receipts'][0]
        self.assertEqual((fresh['font'], fresh['refs'], fresh['pixels']), ('revised', [1], [['10', '01']]))
        self.assertEqual(t.change(), result)
        self.assertEqual(t.read('steps', 'swap')['steps'], trace)

    def test_no_spare(self):
        t, _ = self.stage_swap(2)
        original = t.read('snapshot')
        refused = t.change()
        self.assertEqual((refused['status'], refused['reason']), ('rejected', 'no_safe_path'))
        self.assertEqual(t.read('snapshot'), original)
        self.assertEqual(t.read('steps', 'swap')['steps'], [])
        self.assertEqual(t.read('show')['font'], 'original')
        self.assertEqual(t.change(), refused)
        self.assertEqual(t.issue('still-old', 3)['receipts'][0]['pixels'], [['10', '01']])

    def test_lost_reply(self):
        t, first = self.stage_swap()
        t.delivery.hold('before', 'row', 'evening', 'late', 1)
        self.assertEqual(t.issue('late', 3)['status'], 'pending')
        t.delivery.hold('before', 'change', 'evening', 'swap')
        self.assertEqual(t.change()['status'], 'pending')
        self.assertIsNone(t.read('change', 'swap')['device'])
        self.assertEqual(t.read('steps', 'swap')['steps'], [])
        t.delivery.hold('after', 'step', 'evening', 'swap', 0)
        self.assertEqual(t.change()['status'], 'pending')
        observed = t.read('change', 'swap')
        self.assertEqual((observed['status'], observed['device']['next']), ('pending', 1))
        self.assertEqual(t.read('show')['font'], 'original')
        self.assertEqual(t.issue('new-custom', 3, code=409)['error'], 'change_pending')
        self.assertEqual(t.issue('late', 3)['status'], 'pending')
        self.assertEqual(t.issue('signal', 4)['receipts'][0]['pixels'], [['11', '00']])
        trace = t.read('steps', 'swap')['steps']
        self.assertEqual(len(trace), 1)
        self.assert_two_visible(trace[0]['snapshot'])
        self.assertEqual(t.change(target='original', code=409)['error'], 'change_conflict')
        self.assertEqual(t.read('steps', 'swap')['steps'], trace)
        t.reopen()
        self.assertEqual(t.read('change', 'swap'), observed)
        last = observed['device']['total'] - 1
        t.delivery.hold('after', 'step', 'evening', 'swap', last)
        self.assertEqual(t.change()['status'], 'pending')
        self.assertEqual(t.read('show')['font'], 'original')
        self.assertEqual(t.read('snapshot')['font'], 'revised')
        t.reopen()
        completed = t.read('change', 'swap')
        self.assertEqual((completed['status'], completed['epoch']), ('completed', 1))
        self.assertEqual(t.change(), completed)
        self.assertEqual(t.read('show')['font'], 'revised')
        after = t.read('snapshot')
        expired = t.issue('late', 3)
        self.assertEqual(expired['refused'], [{'row': 1, 'reason': 'stale_font'}])
        self.assertEqual((expired['status'], expired['receipts']), ('rejected', []))
        self.assertEqual(t.read('issue', 'late'), expired)
        self.assertEqual(t.issue('entry', 1), first)
        self.assertEqual(t.read('snapshot'), after)
        self.assertEqual(t.issue('new-custom', 3)['receipts'][0]['seq'], 4)

    def test_equal_pixels_need_no_spare(self):
        t = Theatre(self)
        for glyph in t.sample['old'] + t.sample['new']:
            glyph['pixels'] = ['10', '01']
        t.prepare(2)
        t.audit('revised', 'new')
        t.issue('first', 1)
        t.issue('second', 2)
        self.assertEqual(t.change()['status'], 'completed')
        self.assertEqual(t.read('steps', 'swap')['steps'], [])
        receipt = t.issue('again', 3)['receipts'][0]
        self.assertEqual((receipt['refs'], receipt['pixels']), ([1], [['10', '01']]))

    def test_equal_alias_can_supply_a_temporary_slot(self):
        t = Theatre(self)
        t.sample['old'].append({'char': '丙', 'slot': 2, 'pixels': ['10', '01']})
        t.sample['new'].append({'char': '丙', 'slot': 2, 'pixels': ['10', '01']})
        t.sample['sheet']['cues'][0]['text'] = '甲丙甲'
        t.prepare()
        t.audit('revised', 'new')
        t.issue('entry', 1)
        t.issue('standby', 2)
        outcome = t.change()
        self.assertEqual(outcome['status'], 'completed')
        self.assertEqual(outcome['slots'], [['01', '10'], ['10', '01'], ['10', '01']])
        for entry in t.read('steps', 'swap')['steps']:
            self.assertEqual(entry['snapshot']['rows'][0]['pixels'], [['10', '01']] * 3)

    def test_returning_to_an_old_revision_does_not_revive_a_credential(self):
        t, _ = self.stage_swap()
        t.delivery.hold('before', 'row', 'evening', 'late', 1)
        self.assertEqual(t.issue('late', 3)['status'], 'pending')
        self.assertEqual(t.change()['epoch'], 1)
        self.assertEqual(t.change('return', 'original')['epoch'], 2)
        old = t.issue('late', 3)
        self.assertEqual(old['status'], 'rejected')
        self.assertEqual(t.issue('fresh', 3)['receipts'][0]['epoch'], 2)
