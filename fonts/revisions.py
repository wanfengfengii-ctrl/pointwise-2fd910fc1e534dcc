import json
from dataclasses import asdict, dataclass

from control.storage import BusinessError, array_value, canonical, identifier, integer, object_value, write_transaction
from fonts.coverage import CoverageRecord, check_coverage
from fonts.glyphs import Glyph, parse_glyph
from fonts.profiles import ScreenProfile, character, parse_screen_profile
from program.cues import normalize_cues
from program.requirements import CharacterUse, collect_character_uses
from program.sheets import parse_cue_sheet
from program.timeline import compile_timeline


@dataclass(frozen=True)
class FontRevision:
    id: str
    profile: ScreenProfile
    characters: dict[str, int]
    slots: tuple[Glyph | None, ...]
    coverage: tuple[CoverageRecord, ...]

    def as_dict(self):
        return {
            'id': self.id, 'profile': self.profile.as_dict(), 'characters': self.characters,
            'slots': [None if pixels is None else list(pixels) for pixels in self.slots],
            'coverage': [asdict(record) for record in self.coverage],
        }


def install_font_schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS font_revisions (id TEXT PRIMARY KEY, body TEXT NOT NULL)')


def audit_revision(db, data):
    revision = identifier(data.get('revision'), 'revision')
    profile = parse_screen_profile(data.get('profile'))
    slots = [None] * profile.slots
    characters = {}
    for entry in array_value(data.get('glyphs'), 'glyphs'):
        glyph = object_value(entry, 'glyph')
        char = character(glyph.get('char'))
        slot = integer(glyph.get('slot'), 'slot', 0)
        if slot >= profile.slots:
            raise BusinessError('slot_out_of_range', char=char, slot=slot)
        if slots[slot] is not None:
            raise BusinessError('duplicate_slot', char=char, slot=slot)
        if char in profile.builtins or char in characters:
            raise BusinessError('duplicate_character', char=char, slot=slot)
        slots[slot] = parse_glyph(glyph.get('pixels'), profile.glyph_rows, profile.glyph_cols, char=char, slot=slot)
        characters[char] = slot
    uses = ()
    if 'sheet' in data:
        draft = parse_cue_sheet(data['sheet'])
        uses = collect_character_uses(compile_timeline(normalize_cues(draft, profile.rows)))
    font = FontRevision(revision, profile, characters, tuple(slots), check_coverage(uses, profile, characters))
    body = canonical(font.as_dict())
    with write_transaction(db):
        previous = db.execute('SELECT body FROM font_revisions WHERE id = ?', (revision,)).fetchone()
        if previous is None:
            db.execute('INSERT INTO font_revisions VALUES (?, ?)', (revision, body))
        elif previous['body'] != body:
            raise BusinessError('revision_conflict', 409, revision=revision)
    return font


def read_revision(db, revision):
    row = db.execute('SELECT body FROM font_revisions WHERE id = ?', (revision,)).fetchone()
    if row is None:
        raise BusinessError('revision_not_found', 404, revision=revision)
    data = json.loads(row['body'])
    return FontRevision(
        data['id'], parse_screen_profile(data['profile']), data['characters'],
        tuple(None if glyph is None else tuple(glyph) for glyph in data['slots']),
        tuple(CoverageRecord(CharacterUse(**record['use']), record['source'], record['slot'])
              for record in data['coverage']),
    )
