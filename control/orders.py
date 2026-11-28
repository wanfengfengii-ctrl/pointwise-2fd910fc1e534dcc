import json
from dataclasses import asdict, dataclass

from control.storage import BusinessError, canonical


@dataclass(frozen=True)
class ShowOrder:
    show: str
    screen: str
    sheet: str
    profile: str
    font: str
    epoch: int
    status: str

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class IssueRecord:
    show: str
    screen: str
    issue: str
    beat: int
    font: str
    epoch: int
    writes: list[dict]


@dataclass(frozen=True)
class ChangeOrder:
    show: str
    screen: str
    op: str
    target: str
    base_epoch: int
    status: str
    result: dict | None = None


def install_order_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS show_orders (
        show TEXT PRIMARY KEY, screen TEXT NOT NULL,
        sheet TEXT NOT NULL REFERENCES cue_sheets(id), profile TEXT NOT NULL,
        font TEXT NOT NULL REFERENCES font_revisions(id), epoch INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('opening', 'open', 'closed')))''')
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS one_show_on_screen
        ON show_orders(screen) WHERE status IN ('opening', 'open')''')
    db.execute('''CREATE TABLE IF NOT EXISTS issues (
        show TEXT NOT NULL REFERENCES show_orders(show), issue TEXT NOT NULL,
        body TEXT NOT NULL, PRIMARY KEY (show, issue))''')
    db.execute('''CREATE TABLE IF NOT EXISTS change_orders (
        show TEXT NOT NULL REFERENCES show_orders(show), screen TEXT NOT NULL, op TEXT NOT NULL,
        target TEXT NOT NULL REFERENCES font_revisions(id), base_epoch INTEGER NOT NULL,
        status TEXT NOT NULL, result TEXT, PRIMARY KEY (show, op))''')
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS one_pending_change
        ON change_orders(show) WHERE status = 'pending' ''')


def find_show(db, show):
    row = db.execute('SELECT * FROM show_orders WHERE show = ?', (show,)).fetchone()
    return None if row is None else ShowOrder(**dict(row))


def read_show(db, show, screen=None):
    order = find_show(db, show)
    if order is None:
        raise BusinessError('show_not_found', 404, show=show)
    if screen is not None and order.screen != screen:
        raise BusinessError('screen_mismatch', 409, show=show, screen=screen)
    return order


def read_issue(db, show, issue):
    row = db.execute('SELECT body FROM issues WHERE show = ? AND issue = ?', (show, issue)).fetchone()
    return None if row is None else IssueRecord(**json.loads(row['body']))


def record_issue(db, issue):
    previous = read_issue(db, issue.show, issue.issue)
    if previous is not None:
        if previous.beat != issue.beat or previous.screen != issue.screen:
            raise BusinessError('issue_conflict', 409, issue=issue.issue)
        return previous
    db.execute('INSERT INTO issues VALUES (?, ?, ?)', (issue.show, issue.issue, canonical(asdict(issue))))
    return issue


def read_issues(db, show):
    return tuple(IssueRecord(**json.loads(row['body'])) for row in db.execute(
        'SELECT body FROM issues WHERE show = ? ORDER BY issue', (show,)
    ))


def read_change_order(db, show, op):
    row = db.execute('SELECT * FROM change_orders WHERE show = ? AND op = ?', (show, op)).fetchone()
    if row is None:
        return None
    fields = dict(row)
    if fields['result'] is not None:
        fields['result'] = json.loads(fields['result'])
    return ChangeOrder(**fields)


def pending_change(db, show):
    row = db.execute("SELECT op FROM change_orders WHERE show = ? AND status = 'pending'", (show,)).fetchone()
    return None if row is None else row['op']


def bind_change_order(db, order):
    existing = read_change_order(db, order.show, order.op)
    if existing is not None:
        if (existing.screen, existing.target) != (order.screen, order.target):
            raise BusinessError('change_conflict', 409, op=order.op)
        return existing
    pending = pending_change(db, order.show)
    if pending is not None:
        raise BusinessError('another_change_pending', 409, op=pending)
    db.execute('INSERT INTO change_orders VALUES (?, ?, ?, ?, ?, ?, NULL)', (
        order.show, order.screen, order.op, order.target, order.base_epoch, order.status
    ))
    return order


def end_show(db, show):
    changed = db.execute("UPDATE show_orders SET status = 'closed' WHERE show = ? AND status = 'open'", (show,))
    if changed.rowcount != 1:
        raise BusinessError('show_not_ready', 409, show=show)
