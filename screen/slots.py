import json
from dataclasses import dataclass

from control.storage import BusinessError, canonical, integer, write_transaction
from fonts.glyphs import Glyph, parse_glyph
from fonts.profiles import ScreenProfile, parse_screen_profile


@dataclass(frozen=True)
class SlotTable:
    show: str
    screen: str
    profile: ScreenProfile
    font: str
    epoch: int
    accepting: bool
    active_change: str | None
    slots: tuple[Glyph | None, ...]

    def as_list(self):
        return [None if pixels is None else list(pixels) for pixels in self.slots]


def install_slot_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS screen_devices (
        show TEXT PRIMARY KEY REFERENCES show_orders(show), screen TEXT NOT NULL,
        profile TEXT NOT NULL, font TEXT NOT NULL REFERENCES font_revisions(id),
        epoch INTEGER NOT NULL, accepting INTEGER NOT NULL, active_change TEXT,
        slots TEXT NOT NULL)''')


def read_slots(db, show, screen):
    row = db.execute('SELECT * FROM screen_devices WHERE show = ? AND screen = ?', (show, screen)).fetchone()
    if row is None:
        raise BusinessError('screen_not_loaded', 409, show=show, screen=screen)
    return SlotTable(
        show, screen, parse_screen_profile(json.loads(row['profile'])), row['font'], row['epoch'],
        bool(row['accepting']), row['active_change'],
        tuple(None if pixels is None else tuple(pixels) for pixels in json.loads(row['slots'])),
    )


def load_initial_slots(db, show, screen, font):
    with write_transaction(db):
        binding = db.execute('SELECT screen, profile, font, status FROM show_orders WHERE show = ?', (show,)).fetchone()
        if binding is None or binding['screen'] != screen or binding['profile'] != font.profile.id:
            raise BusinessError('screen_binding_mismatch', 409, show=show, screen=screen)
        existing = db.execute('SELECT show FROM screen_devices WHERE show = ?', (show,)).fetchone()
        if existing is None:
            if binding['status'] != 'opening' or binding['font'] != font.id:
                raise BusinessError('initial_load_refused', 409, show=show)
            db.execute('INSERT INTO screen_devices VALUES (?, ?, ?, ?, 0, 1, NULL, ?)', (
                show, screen, canonical(font.profile.as_dict()), font.id, canonical(font.as_dict()['slots'])
            ))
        return read_slots(db, show, screen)


def write_slot(db, show, screen, slot, pixels):
    table = read_slots(db, show, screen)
    slot = integer(slot, 'slot', 0)
    if slot >= table.profile.slots:
        raise BusinessError('slot_out_of_range', slot=slot)
    replacement = None
    if pixels is not None:
        replacement = parse_glyph(pixels, table.profile.glyph_rows, table.profile.glyph_cols, slot=slot)
    slots = list(table.slots)
    slots[slot] = replacement
    db.execute('UPDATE screen_devices SET slots = ? WHERE show = ? AND screen = ?', (canonical(slots), show, screen))


def stop_accepting(db, show, screen):
    changed = db.execute('''UPDATE screen_devices SET accepting = 0
        WHERE show = ? AND screen = ? AND accepting = 1 AND active_change IS NULL''', (show, screen))
    if changed.rowcount != 1:
        raise BusinessError('screen_cut_unavailable', 409, show=show, screen=screen)
