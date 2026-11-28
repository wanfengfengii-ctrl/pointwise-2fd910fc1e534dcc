"""Re-enact a live font change using the public HTTP endpoints."""
import unittest

from tests.fixtures import Theatre


MARKER = 'FONT_CHANGE_VISIBLE_HANDOFF_MISMATCH'
OLD_ROWS = [(1, '甲', [['10', '01']]), (2, '乙', [['01', '10']])]
NEW_SLOTS = [['01', '10'], ['10', '01'], None]


class FontChangeIncident(unittest.TestCase):
    def setUp(self):
        self.theatre = Theatre(self)
        self.theatre.prepare()
        self.theatre.audit('revised', 'new')
        self.entry = self.theatre.issue('entry', 1)
        self.theatre.issue('standby', 2)
        self.assertEqual(self.visible(self.theatre.read('snapshot')), OLD_ROWS)

    @staticmethod
    def visible(snapshot):
        return [(row['row'], row['text'], row['pixels']) for row in snapshot['rows']]

    def test_swap_keeps_each_visible_bitmap(self):
        t = self.theatre
        completed = t.change()
        self.assertEqual((completed['status'], completed.get('slots')), ('completed', NEW_SLOTS))
        steps = t.read('steps', 'swap')['steps']
        self.assertTrue(steps)
        actual = [self.visible(step['snapshot']) for step in steps]
        self.assertEqual(actual, [OLD_ROWS] * len(steps), f'{MARKER} pixels changed during slot swap')

    def test_lookup_after_first_commit(self):
        t = self.theatre
        t.delivery.hold('after', 'step', 'evening', 'swap', 0)
        self.assertEqual(t.change()['status'], 'pending')
        self.assertEqual(len(t.read('steps', 'swap')['steps']), 1)
        device = t.read('snapshot')
        self.assertEqual((device['font'], device['epoch']), ('original', 0))
        lookup = t.read('change', 'swap')
        show = t.read('show')
        self.assertEqual((lookup['status'], show['font'], show['epoch']), ('pending', 'original', 0),
                         f'{MARKER} lookup advanced the show before the screen finished')

    def test_late_old_issue_and_closeout_after_restart(self):
        t = self.theatre
        t.delivery.hold('before', 'row', 'evening', 'late', 1)
        self.assertEqual(t.issue('late', 3)['status'], 'pending')
        t.delivery.hold('after', 'step', 'evening', 'swap', 0)
        self.assertEqual(t.change()['status'], 'pending')
        signal = t.issue('signal', 4)
        self.assertEqual(signal['receipts'][0]['pixels'], [['11', '00']])
        t.reopen()
        self.assertEqual(t.change()['status'], 'completed')
        late = t.issue('late', 3)
        self.assertEqual(t.issue('entry', 1), self.entry)
        fresh = t.issue('fresh', 3)['receipts'][0]
        self.assertEqual((fresh['font'], fresh['pixels']), ('revised', [['10', '01']]))
        report = t.close()
        self.assertEqual(report['status'], 'sealed')
        t.reopen()
        self.assertEqual(t.report(), report)
        actual = {
            'late_status': late['status'],
            'late_pixels': [row['pixels'] for row in late['receipts']],
            'late_refusals': late['refused'],
            'screen_order': [(row['seq'], row['issue'], row['font']) for row in report['actual']],
            'not_displayed': [(row['issue'], row['row']) for row in report['exceptions']],
        }
        expected = {
            'late_status': 'rejected',
            'late_pixels': [],
            'late_refusals': [{'row': 1, 'reason': 'stale_font'}],
            'screen_order': [(1, 'entry', 'original'), (2, 'standby', 'original'),
                             (3, 'signal', 'original'), (4, 'fresh', 'revised')],
            'not_displayed': [('late', 1)],
        }
        self.assertEqual(actual, expected, f'{MARKER} late first display or closeout disagrees with the issue history')


if __name__ == '__main__':
    unittest.main(verbosity=2)
