import json
from dataclasses import asdict, dataclass

from control.storage import BusinessError, canonical, identifier, write_transaction
from fonts.coverage import check_coverage
from fonts.revisions import read_revision
from program.cues import Cue, normalize_cues
from program.requirements import collect_character_uses
from program.sheets import parse_cue_sheet
from program.timeline import BeatRows, compile_timeline


@dataclass(frozen=True)
class FrozenCueSheet:
    id: str
    program: str
    first: int
    last: int
    revision: str
    profile: str
    cues: tuple[Cue, ...]
    timeline: tuple[BeatRows, ...]

    def as_dict(self):
        return {
            'id': self.id, 'program': self.program, 'first': self.first, 'last': self.last,
            'revision': self.revision, 'profile': self.profile,
            'cues': [asdict(cue) for cue in self.cues],
            'timeline': [batch.as_dict() for batch in self.timeline],
        }


def install_cue_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS cue_sheets (
        id TEXT PRIMARY KEY, revision TEXT NOT NULL REFERENCES font_revisions(id),
        body TEXT NOT NULL)''')


def freeze_cue_sheet(db, data):
    sheet_id = identifier(data.get('id'), 'id')
    revision_id = identifier(data.get('revision'), 'revision')
    draft = parse_cue_sheet(data.get('sheet'))
    with write_transaction(db):
        font = read_revision(db, revision_id)
        cues = normalize_cues(draft, font.profile.rows)
        timeline = compile_timeline(cues)
        check_coverage(collect_character_uses(timeline), font.profile, font.characters)
        sheet = FrozenCueSheet(
            sheet_id, draft.program, draft.first, draft.last, font.id, font.profile.id, cues, timeline
        )
        body = canonical(sheet.as_dict())
        old = db.execute('SELECT body FROM cue_sheets WHERE id = ?', (sheet_id,)).fetchone()
        if old is None:
            db.execute('INSERT INTO cue_sheets VALUES (?, ?, ?)', (sheet_id, font.id, body))
        elif old['body'] != body:
            raise BusinessError('sheet_conflict', 409, id=sheet_id)
        return sheet


def read_frozen_sheet(db, sheet_id):
    row = db.execute('SELECT body FROM cue_sheets WHERE id = ?', (sheet_id,)).fetchone()
    if row is None:
        raise BusinessError('sheet_not_found', 404, id=sheet_id)
    data = json.loads(row['body'])
    data['cues'] = tuple(Cue(**cue) for cue in data['cues'])
    data['timeline'] = tuple(
        BeatRows(batch['beat'], tuple((row['row'], row['text']) for row in batch['rows']))
        for batch in data['timeline']
    )
    return FrozenCueSheet(**data)
