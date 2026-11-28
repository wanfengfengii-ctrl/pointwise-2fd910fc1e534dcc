from dataclasses import dataclass

from control.storage import BusinessError, array_value, identifier, integer, object_value


@dataclass(frozen=True)
class CueSheetDraft:
    program: str
    first: int
    last: int
    cues: tuple[dict, ...]


def parse_cue_sheet(data):
    data = object_value(data, 'sheet')
    program = identifier(data.get('program'), 'program')
    cues = tuple(object_value(cue, 'cue') for cue in array_value(data.get('cues'), 'cues'))
    beats = [integer(cue.get('beat'), 'beat') for cue in cues]
    if 'beat_range' in data:
        bounds = array_value(data['beat_range'], 'beat_range')
        if len(bounds) != 2:
            raise BusinessError('invalid_beat_range')
        first, last = (integer(bound, 'beat_range') for bound in bounds)
    elif beats:
        first, last = min(beats), max(beats)
    else:
        raise BusinessError('missing_beat_range')
    if first > last:
        raise BusinessError('invalid_beat_range')
    for beat in beats:
        if not first <= beat <= last:
            raise BusinessError('cue_outside_range', beat=beat)
    return CueSheetDraft(program, first, last, cues)
