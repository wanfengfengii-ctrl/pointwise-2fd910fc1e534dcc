from dataclasses import asdict, dataclass

from closeout.cutoff import capture_close_cut
from closeout.exceptions import summarize_exceptions
from closeout.reconcile import reconcile_show
from control.orders import end_show, read_show
from control.storage import BusinessError, canonical, write_transaction
from screen.slots import stop_accepting


@dataclass(frozen=True)
class SealedReport:
    show: str
    screen: str
    op: str
    status: str
    actual: list[dict]
    exceptions: list[dict]
    last_seq: int | None

    def as_dict(self):
        return asdict(self)


def install_report_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS sealed_reports (
        show TEXT PRIMARY KEY REFERENCES show_orders(show), screen TEXT NOT NULL, op TEXT NOT NULL,
        body TEXT NOT NULL)''')


def seal_show(db, delivery, show, screen, op):
    from closeout.read import read_sealed_report

    with write_transaction(db):
        order = read_show(db, show, screen)
        if order.status == 'closed':
            existing = read_sealed_report(db, show, screen, op)
            if existing is None:
                raise BusinessError('seal_conflict', 409, show=show, op=op)
            return existing.as_dict()
        cut = capture_close_cut(db, delivery, show, screen, op)
        reconciled = reconcile_show(cut)
        exceptions = [item.as_dict() for item in summarize_exceptions(reconciled)]
        if reconciled.unverified:
            return {'status': 'pending', 'show': show, 'screen': screen, 'op': op, 'exceptions': exceptions}
        actual = [entry.as_dict() for entry in reconciled.actual]
        report = SealedReport(show, screen, op, 'sealed', actual, exceptions, actual[-1]['seq'] if actual else None)
        db.execute('INSERT INTO sealed_reports VALUES (?, ?, ?, ?)', (show, screen, op, canonical(report.as_dict())))
        stop_accepting(db, show, screen)
        end_show(db, show)
        return report.as_dict()
