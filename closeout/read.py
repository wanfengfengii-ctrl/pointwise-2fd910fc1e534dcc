import json

from closeout.seal import SealedReport


def read_sealed_report(db, show, screen, op):
    row = db.execute('SELECT body FROM sealed_reports WHERE show = ? AND screen = ? AND op = ?', (
        show, screen, op
    )).fetchone()
    return None if row is None else SealedReport(**json.loads(row['body']))
