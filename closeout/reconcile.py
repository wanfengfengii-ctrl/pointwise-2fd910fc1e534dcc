from dataclasses import dataclass

from closeout.cutoff import CloseCut
from screen.receipts import FirstReceipt


@dataclass(frozen=True)
class ActualDisplayEntry:
    beat: int
    receipt: FirstReceipt

    def as_dict(self):
        return {'beat': self.beat, **self.receipt.as_dict()}


@dataclass(frozen=True)
class Reconciliation:
    actual: tuple[ActualDisplayEntry, ...]
    not_displayed: tuple[dict, ...]
    unverified: tuple[dict, ...]


def _identity(command):
    return (command['show'], command['screen'], command['issue'], command['row'])


def reconcile_show(cut: CloseCut):
    if cut.pending:
        return Reconciliation((), (), cut.pending)
    expected = {
        _identity(command): (issue.beat, command)
        for issue in cut.issues
        for command in issue.writes
    }
    actual = []
    unverified = []
    seen = set()
    for receipt in sorted(cut.receipts, key=lambda item: item.seq):
        identity = _identity(receipt.command)
        candidate = expected.get(identity)
        if candidate is None or candidate[1] != receipt.command or identity in seen:
            unverified.append({'reason': 'receipt_identity_unverified', 'seq': receipt.seq})
            continue
        beat, _ = candidate
        actual.append(ActualDisplayEntry(beat, receipt))
        seen.add(identity)
    missing = tuple(
        {'issue': command['issue'], 'row': command['row'], 'beat': beat, 'text': command['text'],
         'font': command['font']}
        for identity, (beat, command) in expected.items()
        if identity not in seen
    )
    return Reconciliation(tuple(actual), missing, tuple(unverified))
