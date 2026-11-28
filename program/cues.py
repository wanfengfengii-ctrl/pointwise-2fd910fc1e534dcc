from dataclasses import dataclass

from control.storage import BusinessError, identifier, integer
from program.sheets import CueSheetDraft


@dataclass(frozen=True)
class Cue:
    name: str
    beat: int
    row: int
    text: str


def normalize_cues(draft: CueSheetDraft, screen_rows: int):
    by_name = {}
    for item in draft.cues:
        name = identifier(item.get('name'), 'name')
        beat = integer(item.get('beat'), 'beat')
        row = integer(item.get('row'), 'row', 1)
        text = item.get('text')
        if row > screen_rows:
            raise BusinessError('row_out_of_range', name=name, beat=beat, row=row)
        if not isinstance(text, str) or any(0xD800 <= ord(char) <= 0xDFFF for char in text):
            raise BusinessError('invalid_text', name=name, beat=beat, row=row)
        cue = Cue(name, beat, row, text)
        previous = by_name.get(name)
        if previous is not None and previous != cue:
            raise BusinessError('conflicting_cue_name', 409, name=name, beat=beat, row=row)
        by_name[name] = cue
    return tuple(sorted(by_name.values(), key=lambda cue: (cue.beat, cue.row, cue.name)))
