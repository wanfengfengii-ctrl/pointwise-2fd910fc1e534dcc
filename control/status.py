from dataclasses import asdict, dataclass

from control.changes import inspect_change
from control.orders import read_issue, read_show
from control.storage import BusinessError, read_transaction
from screen.receipts import read_row_outcome


@dataclass(frozen=True)
class IssueResult:
    show: str
    screen: str
    issue: str
    beat: int
    font: str
    status: str
    receipts: list[dict]
    unconfirmed: list[int]
    refused: list[dict]

    def as_dict(self):
        return asdict(self)


def issue_result(issue, outcomes, closed):
    receipts = []
    unconfirmed = []
    refused = []
    for command, outcome in zip(issue.writes, outcomes, strict=True):
        if outcome is None:
            unconfirmed.append(command['row'])
        elif outcome['status'] == 'displayed':
            receipts.append(outcome['receipt'])
        else:
            refused.append({'row': command['row'], 'reason': outcome['reason']})
    if not issue.writes:
        status = 'empty'
    elif unconfirmed and not closed:
        status = 'pending'
    elif refused:
        status = 'rejected'
    elif unconfirmed:
        status = 'not_displayed'
    else:
        status = 'displayed'
    return IssueResult(issue.show, issue.screen, issue.issue, issue.beat, issue.font, status,
                       sorted(receipts, key=lambda receipt: receipt['seq']), unconfirmed, refused)


def lookup_issue(db, show, screen, issue):
    with read_transaction(db):
        order = read_show(db, show, screen)
        record = read_issue(db, show, issue)
        if record is None:
            raise BusinessError('issue_not_found', 404, issue=issue)
        outcomes = [read_row_outcome(db, command) for command in record.writes]
        return issue_result(record, outcomes, order.status == 'closed')


def lookup_change(db, show, screen, op):
    return inspect_change(db, show, screen, op)
