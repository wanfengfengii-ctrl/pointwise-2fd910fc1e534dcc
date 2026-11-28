import unittest

from tests.fixtures import Theatre


class ShowTests(unittest.TestCase):
    def setUp(self):
        self.theatre = Theatre(self)

    def test_fixed_font(self):
        t = self.theatre
        t.sample['sheet']['cues'].append({'name': '同拍标记', 'beat': 1, 'row': 3, 'text': 'B'})
        opened = t.prepare()
        self.assertEqual((opened['status'], opened['sheet'], opened['font'], opened['epoch']),
                         ('open', 'script', 'original', 0))
        self.assertEqual(t.read('snapshot')['slots'], [['10', '01'], ['01', '10'], None])
        first = t.issue('entry', 1)
        second = t.issue('standby', 2)
        receipts = first['receipts'] + second['receipts']
        self.assertEqual([(r['seq'], r['row'], r['font'], r['pixels']) for r in receipts], [
            (1, 1, 'original', [['10', '01']]), (2, 3, 'original', [['11', '00']]),
            (3, 2, 'original', [['01', '10']]),
        ])
        before = t.read('snapshot')
        self.assertEqual(t.issue('entry', 1), first)
        self.assertEqual(t.read('issue', 'entry'), first)
        self.assertEqual(t.issue('empty', 5)['status'], 'empty')
        self.assertEqual(t.issue('outside', 0, code=404)['error'], 'no_such_beat')
        self.assertEqual(t.issue('entry', 2, code=409)['error'], 'issue_conflict')
        self.assertEqual(t.read('snapshot'), before)
        self.assertEqual([row['writes'] for row in before['rows']], [1, 1, 1])

    def test_open_checks_initial_load_after_reopen(self):
        t = self.theatre
        t.audit('original')
        t.freeze()
        self.assertEqual(t.open(profile='wrong', code=409)['error'], 'profile_mismatch')
        self.assertEqual(t.read('show', code=404)['error'], 'show_not_found')
        t.delivery.hold('after', 'load', 'evening', 'foyer')
        self.assertEqual(t.open()['status'], 'opening')
        self.assertEqual(t.issue('too-early', 1, code=409)['error'], 'show_not_ready')
        real = t.read('snapshot')
        self.assertEqual(real['rows'], [])
        self.assertEqual(real['slots'], [['10', '01'], ['01', '10'], None])
        t.reopen()
        self.assertEqual(t.open()['status'], 'open')
        self.assertEqual(t.read('snapshot'), real)
        self.assertEqual(t.issue('first', 1)['receipts'][0]['seq'], 1)

    def test_reply_loss_and_empty_beat_do_not_redraw(self):
        t = self.theatre
        t.prepare()
        t.delivery.hold('after', 'row', 'evening', 'entry', 1)
        unknown = t.issue('entry', 1)
        self.assertEqual((unknown['status'], unknown['receipts']), ('pending', []))
        actual = t.read('snapshot')
        self.assertEqual(actual['rows'][0]['writes'], 1)
        t.reopen()
        found = t.read('issue', 'entry')
        self.assertEqual(found['receipts'][0]['seq'], 1)
        self.assertEqual(t.issue('entry', 1), found)
        self.assertEqual(t.issue('gap', 5)['receipts'], [])
        self.assertEqual(t.read('snapshot'), actual)

    def test_partial_issue_has_individual_evidence(self):
        t = self.theatre
        t.sample['sheet']['cues'].append({'name': '同拍值班', 'beat': 1, 'row': 3, 'text': 'B'})
        t.prepare()
        t.delivery.hold('before', 'row', 'evening', 'batch', 1)
        partial = t.issue('batch', 1)
        self.assertEqual(partial['status'], 'pending')
        self.assertEqual(partial['unconfirmed'], [1])
        self.assertEqual([(r['row'], r['seq']) for r in partial['receipts']], [(3, 1)])
        self.assertEqual(t.read('issue', 'batch'), partial)
        completed = t.issue('batch', 1)
        self.assertEqual(completed['status'], 'displayed')
        self.assertEqual([(r['row'], r['seq']) for r in completed['receipts']], [(3, 1), (1, 2)])
