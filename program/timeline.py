from bisect import bisect_left
from dataclasses import dataclass

from control.storage import BusinessError, integer
from program.cues import Cue


class CueConflict(BusinessError):
    def __init__(self, beat, row):
        super().__init__('cue_conflict', 409, beat=beat, row=row)


@dataclass(frozen=True)
class BeatRows:
    beat: int
    rows: tuple[tuple[int, str], ...]

    def as_dict(self):
        return {'beat': self.beat, 'rows': [{'row': row, 'text': text} for row, text in self.rows]}


def compile_timeline(cues: tuple[Cue, ...]):
    by_beat = {}
    for cue in cues:
        by_row = by_beat.setdefault(cue.beat, {})
        if cue.row in by_row and by_row[cue.row] != cue.text:
            raise CueConflict(cue.beat, cue.row)
        by_row[cue.row] = cue.text
    return tuple(BeatRows(beat, tuple(sorted(rows.items()))) for beat, rows in sorted(by_beat.items()))


def rows_at_beat(timeline, first, last, beat):
    beat = integer(beat, 'beat')
    if not first <= beat <= last:
        raise BusinessError('no_such_beat', 404, beat=beat, first=first, last=last)
    offset = bisect_left(timeline, beat, key=lambda batch: batch.beat)
    if offset < len(timeline) and timeline[offset].beat == beat:
        return timeline[offset]
    return BeatRows(beat, ())
