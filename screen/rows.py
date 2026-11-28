import json
from dataclasses import asdict, dataclass

from control.storage import BusinessError, canonical, integer, write_transaction
from fonts.glyphs import same_pixels
from fonts.profiles import builtin_glyph
from screen.receipts import read_row_outcome, record_first_receipt
from screen.slots import read_slots


@dataclass(frozen=True)
class RowWrite:
    show: str
    screen: str
    issue: str
    row: int
    text: str
    font: str
    epoch: int
    refs: tuple[int | str, ...]

    def as_dict(self):
        return {**asdict(self), 'refs': list(self.refs)}


@dataclass(frozen=True)
class LiveRow:
    row: int
    text: str
    refs: tuple[int | str, ...]
    writes: int


def install_row_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS screen_rows (
        show TEXT NOT NULL REFERENCES screen_devices(show), screen TEXT NOT NULL,
        row INTEGER NOT NULL, text TEXT NOT NULL, refs TEXT NOT NULL, writes INTEGER NOT NULL,
        PRIMARY KEY (show, screen, row))''')


def read_rows(db, show, screen):
    return tuple(LiveRow(row['row'], row['text'], tuple(json.loads(row['refs'])), row['writes'])
                 for row in db.execute('''SELECT row, text, refs, writes FROM screen_rows
                     WHERE show = ? AND screen = ? ORDER BY row''', (show, screen)))


def pixels_for(table, refs):
    pixels = []
    for ref in refs:
        if isinstance(ref, str):
            pixels.append(builtin_glyph(table.profile, ref))
        elif type(ref) is int and 0 <= ref < len(table.slots) and table.slots[ref] is not None:
            pixels.append(table.slots[ref])
        else:
            raise BusinessError('invalid_slot_reference', slot=ref)
    return tuple(pixels)


def apply_row_write(db, write):
    command = write.as_dict()
    with write_transaction(db):
        prior = read_row_outcome(db, command)
        if prior is not None:
            return prior
        table = read_slots(db, write.show, write.screen)
        if not table.accepting:
            return None
        row = integer(write.row, 'row', 1)
        if row > table.profile.rows or len(write.refs) != len(write.text):
            raise BusinessError('invalid_row_write', row=row)
        for char, ref in zip(write.text, write.refs, strict=True):
            if (isinstance(ref, str) and ref != char) or (type(ref) is int and char in table.profile.builtins):
                raise BusinessError('invalid_character_reference', row=row, char=char)
        pixels = pixels_for(table, write.refs)
        db.execute('''INSERT INTO screen_rows VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(show, screen, row) DO UPDATE SET
            text = excluded.text, refs = excluded.refs, writes = screen_rows.writes + 1''', (
            write.show, write.screen, row, write.text, canonical(write.refs)
        ))
        receipt = record_first_receipt(db, command, pixels)
        return {'status': 'displayed', 'receipt': receipt.as_dict()}


def repoint_row(db, show, screen, row, source, destination):
    live = db.execute('SELECT refs FROM screen_rows WHERE show = ? AND screen = ? AND row = ?', (
        show, screen, row
    )).fetchone()
    if live is None:
        return
    refs = json.loads(live['refs'])
    if source not in refs:
        return
    table = read_slots(db, show, screen)
    left, right = pixels_for(table, (source, destination))
    if not same_pixels(left, right):
        raise BusinessError('repoint_changes_pixels', 409, row=row, source=source, destination=destination)
    new_refs = [destination if ref == source else ref for ref in refs]
    db.execute('UPDATE screen_rows SET refs = ? WHERE show = ? AND screen = ? AND row = ?', (
        canonical(new_refs), show, screen, row
    ))
