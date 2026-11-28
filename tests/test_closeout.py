import unittest

from tests.fixtures import Theatre


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.theatre = Theatre(self)
        self.theatre.prepare()

    def test_report(self):
        t = self.theatre
        t.audit('revised', 'new')
        t.delivery.hold('before', 'row', 'evening', 'first-issue', 1)
        self.assertEqual(t.issue('first-issue', 1)['status'], 'pending')
        actual_first = t.issue('second-issue', 2)['receipts'][0]
        actual_second = t.issue('first-issue', 1)['receipts'][0]
        self.assertEqual(t.change()['status'], 'completed')
        actual_third = t.issue('after-change', 3)['receipts'][0]
        t.delivery.hold('before', 'row', 'evening', 'missed', 1)
        self.assertEqual(t.issue('missed', 6)['status'], 'pending')
        report = t.close()
        self.assertEqual(report['status'], 'sealed')
        self.assertEqual(report['last_seq'], 3)
        self.assertEqual(report['actual'], [
            {'beat': 2, **actual_first}, {'beat': 1, **actual_second}, {'beat': 3, **actual_third},
        ])
        self.assertEqual([(entry['seq'], entry['issue'], entry['font']) for entry in report['actual']], [
            (1, 'second-issue', 'original'), (2, 'first-issue', 'original'), (3, 'after-change', 'revised'),
        ])
        self.assertEqual(report['exceptions'], [
            {'status': 'not_displayed', 'issue': 'missed', 'row': 1, 'beat': 6, 'text': '甲', 'font': 'revised'},
        ])
        t.reopen()
        self.assertEqual(t.report(), report)
        self.assertEqual(t.close(), report)
        self.assertEqual(t.close('different', code=409)['error'], 'seal_conflict')
        self.assertEqual(t.issue('missed', 6)['status'], 'not_displayed')
        self.assertEqual(t.issue('first-issue', 1)['receipts'], [actual_second])
        self.assertEqual(t.issue('new-after-close', 6, code=409)['error'], 'show_not_ready')
        self.assertFalse(t.read('snapshot')['accepting'])

    def test_unverified_cut(self):
        t = self.theatre
        t.issue('visible', 1)
        t.delivery.hold('after', 'cut', 'evening', 'handoff')
        pending = t.close()
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(pending['exceptions'], [
            {'status': 'pending', 'reason': 'screen_cut_unverified', 'screen': 'foyer'},
        ])
        self.assertEqual(t.report(code=404)['error'], 'report_not_found')
        self.assertEqual(t.read('show')['status'], 'open')
        self.assertTrue(t.read('snapshot')['accepting'])
        t.reopen()
        later = t.issue('still-live', 2)['receipts'][0]
        report = t.close()
        self.assertEqual(report['actual'][-1], {'beat': 2, **later})
        self.assertEqual(t.read('show')['status'], 'closed')

    def test_close_waits_for_pending_change(self):
        t = self.theatre
        t.issue('first', 1)
        t.issue('second', 2)
        t.audit('revised', 'new')
        t.delivery.hold('after', 'step', 'evening', 'swap', 0)
        self.assertEqual(t.change()['status'], 'pending')
        pending = t.close()
        self.assertEqual(pending['exceptions'], [{'status': 'pending', 'reason': 'change_pending', 'op': 'swap'}])
        self.assertEqual(t.read('show')['status'], 'open')
        self.assertEqual(t.change()['status'], 'completed')
        self.assertEqual(t.close()['status'], 'sealed')
