import unittest

from tests.fixtures import Theatre


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.theatre = Theatre(self)

    def test_cues(self):
        t = self.theatre
        t.sample['sheet'] = {'program': '短场', 'cues': [
            {'name': '行二', 'beat': 3, 'row': 2, 'text': '乙甲'},
            {'name': '末拍', 'beat': 5, 'row': 1, 'text': '甲'},
            {'name': '行一', 'beat': 3, 'row': 1, 'text': 'B'},
            {'name': '行一复条', 'beat': 3, 'row': 1, 'text': 'B'},
        ]}
        audit = t.audit('original')
        first = t.freeze()
        expected = [{'row': 1, 'text': 'B'}, {'row': 2, 'text': '乙甲'}]
        self.assertEqual(first['timeline'][0], {'beat': 3, 'rows': expected})
        self.assertEqual((first['first'], first['last']), (3, 5))
        self.assertEqual(t.call('/freeze', query={'id': 'script', 'beat': 4}), {'beat': 4, 'rows': []})
        self.assertEqual(t.call('/freeze', query={'id': 'script', 'beat': 2}, code=404)['error'], 'no_such_beat')
        self.assertEqual([(item['use']['char'], item['slot']) for item in audit['coverage']],
                         [('B', None), ('乙', 1), ('甲', 0), ('甲', 0)])
        t.sample['sheet']['cues'][3]['text'] = 'B甲'
        t.sample['sheet']['cues'][2]['text'] = 'B甲'
        other = t.freeze('script-edited')
        self.assertEqual(other['timeline'][0]['rows'][0]['text'], 'B甲')
        self.assertEqual(t.freeze(code=409)['error'], 'sheet_conflict')
        t.reopen()
        self.assertEqual(t.call('/freeze', query={'id': 'script'}), first)
        self.assertEqual(t.call('/freeze', query={'id': 'script-edited'}), other)
        self.assertEqual(t.call('/audit', query={'revision': 'original'}), audit)

    def test_same_row_conflict(self):
        t = self.theatre
        t.audit('original', with_sheet=False)
        t.sample['sheet'] = {'program': '短场', 'cues': [
            {'name': '先稿', 'beat': 7, 'row': 2, 'text': '甲'},
            {'name': '后稿', 'beat': 7, 'row': 2, 'text': '乙'},
        ]}
        expected = {'error': 'cue_conflict', 'beat': 7, 'row': 2}
        self.assertEqual(t.freeze(code=409), expected)
        t.sample['sheet']['cues'].reverse()
        self.assertEqual(t.freeze(code=409), expected)
        self.assertEqual(t.call('/freeze', query={'id': 'script'}, code=404)['error'], 'sheet_not_found')
        self.assertEqual(t.open(code=404)['error'], 'sheet_not_found')
        self.assertEqual(t.read('show', code=404)['error'], 'show_not_found')

    def test_missing_glyph(self):
        t = self.theatre
        t.sample['sheet'] = {'program': '双行', 'cues': [
            {'name': '标记', 'beat': 1, 'row': 1, 'text': 'B'},
            {'name': '缺字', 'beat': 1, 'row': 2, 'text': '丙B丙'},
        ]}
        locations = [{'beat': 1, 'row': 2, 'position': position, 'char': '丙'} for position in (0, 2)]
        expected = {'error': 'missing_glyph', 'locations': locations}
        self.assertEqual(t.audit('original', code=400), expected)
        self.assertEqual(t.call('/audit', query={'revision': 'original'}, code=404)['error'], 'revision_not_found')
        t.audit('original', with_sheet=False)
        self.assertEqual(t.freeze(code=400), expected)
        self.assertEqual(t.open(code=404)['error'], 'sheet_not_found')
        t.sample['old'].append({'char': '丙', 'slot': 2, 'pixels': ['11', '11']})
        t.audit('filled')
        t.freeze(revision='filled')
        self.assertEqual(t.open()['font'], 'filled')
        shown = t.issue('check', 1)
        self.assertEqual(shown['receipts'][1]['pixels'], [['11', '11'], ['11', '00'], ['11', '11']])

    def test_audit_slot_rules(self):
        t = self.theatre
        profile = t.sample['profile']
        first = t.sample['old'][0]
        settings = [
            ([first, {'char': '乙', 'slot': 0, 'pixels': ['00', '11']}], 'duplicate_slot'),
            ([{**first, 'slot': 3}], 'slot_out_of_range'),
            ([{**first, 'slot': True}], 'invalid_integer'),
            ([{**first, 'char': 'B'}], 'duplicate_character'),
            ([{**first, 'pixels': ['10']}], 'invalid_glyph_height'),
            ([{**first, 'pixels': ['1', '11']}], 'invalid_glyph_width'),
            ([{**first, 'pixels': ['1x', '11']}], 'invalid_pixel'),
        ]
        for glyphs, expected in settings:
            with self.subTest(expected=expected):
                response = t.call('/audit', body={'revision': 'bad', 'profile': profile, 'glyphs': glyphs}, code=400)
                self.assertEqual(response['error'], expected)
        self.assertEqual(t.call('/audit', query={'revision': 'bad'}, code=404)['error'], 'revision_not_found')
        self.assertEqual(t.audit('original')['slots'], [['10', '01'], ['01', '10'], None])
