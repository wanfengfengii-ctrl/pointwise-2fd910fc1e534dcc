from control.orders import IssueRecord, pending_change, read_issue, read_show, record_issue
from control.status import IssueResult as IssueResult
from control.status import issue_result
from control.storage import BusinessError, DeliveryUnknown, integer, write_transaction
from fonts.revisions import read_revision
from program.freeze import read_frozen_sheet
from program.timeline import rows_at_beat
from screen.rows import RowWrite, apply_row_write


def _prepare_issue(db, show, screen, issue, beat):
    order = read_show(db, show, screen)
    previous = read_issue(db, show, issue)
    if previous is not None:
        if previous.beat != beat or previous.screen != screen:
            raise BusinessError('issue_conflict', 409, issue=issue)
        return order, previous
    if order.status != 'open':
        raise BusinessError('show_not_ready', 409, show=show)
    sheet = read_frozen_sheet(db, order.sheet)
    batch = rows_at_beat(sheet.timeline, sheet.first, sheet.last, beat)
    font = read_revision(db, order.font)
    writes = []
    for row, text in batch.rows:
        refs = tuple(char if char in font.profile.builtins else font.characters[char] for char in text)
        writes.append(RowWrite(show, screen, issue, row, text, font.id, order.epoch, refs).as_dict())
    if any(type(ref) is int for write in writes for ref in write['refs']):
        active = pending_change(db, show)
        if active is not None:
            raise BusinessError('change_pending', 409, op=active)
    return order, record_issue(db, IssueRecord(show, screen, issue, beat, font.id, order.epoch, writes))


def issue_beat(db, delivery, show, screen, issue, beat):
    beat = integer(beat, 'beat')
    with write_transaction(db):
        order, recorded = _prepare_issue(db, show, screen, issue, beat)
    outcomes = []
    for command in recorded.writes:
        write = RowWrite(**{**command, 'refs': tuple(command['refs'])})
        try:
            outcome = delivery.deliver('row', (show, issue, write.row), lambda: apply_row_write(db, write))
        except DeliveryUnknown:
            outcome = None
        outcomes.append(outcome)
    return issue_result(recorded, outcomes, order.status == 'closed')
