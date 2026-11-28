import json
from dataclasses import dataclass

from control.storage import BusinessError, canonical


@dataclass(frozen=True)
class FirstReceipt:
    seq: int
    command: dict
    pixels: list[list[str]]

    def as_dict(self):
        return {**self.command, 'seq': self.seq, 'pixels': self.pixels}


def install_receipt_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS first_receipts (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, show TEXT NOT NULL REFERENCES screen_devices(show),
        screen TEXT NOT NULL, issue TEXT NOT NULL, row INTEGER NOT NULL,
        command TEXT NOT NULL, pixels TEXT NOT NULL, UNIQUE (show, screen, issue, row))''')
    db.execute('''CREATE TABLE IF NOT EXISTS display_refusals (
        show TEXT NOT NULL REFERENCES screen_devices(show), screen TEXT NOT NULL,
        issue TEXT NOT NULL, row INTEGER NOT NULL, command TEXT NOT NULL, reason TEXT NOT NULL,
        PRIMARY KEY (show, screen, issue, row))''')


def _identity(command):
    return tuple(command[key] for key in ('show', 'screen', 'issue', 'row'))


def _receipt(row):
    return FirstReceipt(row['seq'], json.loads(row['command']), json.loads(row['pixels']))


def record_first_receipt(db, command, pixels):
    frozen_pixels = [list(glyph) for glyph in pixels]
    cursor = db.execute('''INSERT INTO first_receipts (show, screen, issue, row, command, pixels)
        VALUES (?, ?, ?, ?, ?, ?)''', (*_identity(command), canonical(command), canonical(frozen_pixels)))
    return FirstReceipt(cursor.lastrowid, command, frozen_pixels)


def read_first_receipt(db, show, screen, issue, row):
    record = db.execute('''SELECT seq, command, pixels FROM first_receipts
        WHERE show = ? AND screen = ? AND issue = ? AND row = ?''', (show, screen, issue, row)).fetchone()
    return None if record is None else _receipt(record)


def list_show_receipts(db, show, screen):
    return tuple(_receipt(row) for row in db.execute('''SELECT seq, command, pixels FROM first_receipts
        WHERE show = ? AND screen = ? ORDER BY seq''', (show, screen)))


def remember_refusal(db, command, reason):
    db.execute('INSERT INTO display_refusals VALUES (?, ?, ?, ?, ?, ?)', (
        *_identity(command), canonical(command), reason
    ))
    return {'status': 'rejected', 'reason': reason}


def read_row_outcome(db, command):
    receipt = read_first_receipt(db, *_identity(command))
    if receipt is not None:
        if receipt.command != command:
            raise BusinessError('row_write_conflict', 409, issue=command['issue'], row=command['row'])
        return {'status': 'displayed', 'receipt': receipt.as_dict()}
    refused = db.execute('''SELECT command, reason FROM display_refusals
        WHERE show = ? AND screen = ? AND issue = ? AND row = ?''', _identity(command)).fetchone()
    if refused is not None:
        if refused['command'] != canonical(command):
            raise BusinessError('row_write_conflict', 409, issue=command['issue'], row=command['row'])
        return {'status': 'rejected', 'reason': refused['reason']}
    return None
