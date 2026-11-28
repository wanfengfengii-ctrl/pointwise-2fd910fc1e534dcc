from dataclasses import dataclass

from control.orders import IssueRecord, pending_change, read_issues, read_show
from control.storage import BusinessError, DeliveryUnknown
from screen.receipts import FirstReceipt, list_show_receipts
from screen.slots import read_slots


@dataclass(frozen=True)
class CloseCut:
    show: str
    screen: str
    issues: tuple[IssueRecord, ...]
    receipts: tuple[FirstReceipt, ...]
    pending: tuple[dict, ...]


def capture_close_cut(db, delivery, show, screen, op):
    order = read_show(db, show, screen)
    if order.status != 'open':
        raise BusinessError('show_not_ready', 409, show=show)
    active = pending_change(db, show)
    if active is not None:
        return CloseCut(show, screen, (), (), ({'reason': 'change_pending', 'op': active},))
    device = read_slots(db, show, screen)
    if not device.accepting or device.active_change is not None or (device.font, device.epoch) != (order.font, order.epoch):
        return CloseCut(show, screen, (), (), ({'reason': 'screen_cut_unverified', 'screen': screen},))
    issues = read_issues(db, show)
    try:
        receipts = delivery.deliver('cut', (show, op), lambda: list_show_receipts(db, show, screen))
    except DeliveryUnknown:
        return CloseCut(show, screen, issues, (), ({'reason': 'screen_cut_unverified', 'screen': screen},))
    return CloseCut(show, screen, issues, receipts, ())
