from dataclasses import dataclass

from control.orders import ChangeOrder, bind_change_order, read_change_order, read_show
from control.storage import BusinessError, DeliveryUnknown, canonical, write_transaction
from fonts.coverage import check_coverage
from fonts.revisions import read_revision
from program.freeze import read_frozen_sheet
from program.requirements import collect_character_uses
from screen.changes import commit_step, read_screen_change, submit_screen_change


@dataclass(frozen=True)
class ChangeRequest:
    show: str
    screen: str
    op: str
    target: str


def _public(order, device=None):
    if order.result is not None:
        return order.result
    return {'show': order.show, 'screen': order.screen, 'op': order.op, 'target': order.target,
            'status': 'pending', 'device': device}


def require_change(db, show, screen, op):
    read_show(db, show, screen)
    order = read_change_order(db, show, op)
    if order is None:
        raise BusinessError('change_not_found', 404, op=op)
    return order


def inspect_change(db, show, screen, op):
    with write_transaction(db):
        order = require_change(db, show, screen, op)
        if order.result is not None:
            return order.result
        device = read_screen_change(db, show, screen, op)
        if device is None:
            return _public(order)
        if (device['target'], device['base_epoch']) != (order.target, order.base_epoch):
            return _public(order)
        if device["status"] == "pending" and device["next"] == 0:
            return _public(order, device)
        result = _public(order, device)
        if device["status"] == "rejected":
            result.update(status="rejected", reason=device["reason"])
        elif device["status"] in ("pending", "completed"):
            current = read_show(db, show, screen)
            if current.status != "open" or current.epoch != order.base_epoch:
                return _public(order, device)
            target = read_revision(db, order.target)
            epoch = order.base_epoch + 1
            db.execute("UPDATE show_orders SET font = ?, epoch = ? WHERE show = ?", (target.id, epoch, show))
            result.update(status="completed", epoch=epoch, slots=target.as_dict()["slots"])
        else:
            return _public(order)
        db.execute('UPDATE change_orders SET status = ?, result = ? WHERE show = ? AND op = ?', (
            result['status'], canonical(result), show, op
        ))
        return result


def submit_change(db, delivery, request):
    with write_transaction(db):
        show = read_show(db, request.show, request.screen)
        previous = read_change_order(db, request.show, request.op)
        if previous is None:
            if show.status != 'open':
                raise BusinessError('show_not_ready', 409, show=show.show)
            font = read_revision(db, request.target)
            current = read_revision(db, show.font)
            if current.profile != font.profile:
                raise BusinessError('profile_mismatch', 409, target=font.id)
            sheet = read_frozen_sheet(db, show.sheet)
            check_coverage(collect_character_uses(sheet.timeline), font.profile, font.characters)
        bind_change_order(db, ChangeOrder(
            request.show, request.screen, request.op, request.target, show.epoch, 'pending'
        ))
    return resume_change(db, delivery, request.show, request.screen, request.op)


def resume_change(db, delivery, show, screen, op):
    order = require_change(db, show, screen, op)
    if order.result is not None:
        return order.result
    font = read_revision(db, order.target)
    try:
        device = delivery.deliver('change', (show, op), lambda: submit_screen_change(
            db, show, screen, op, order.base_epoch, font
        ))
        while device['status'] == 'pending':
            index = device['next']
            device = delivery.deliver('step', (show, op, index), lambda: commit_step(db, show, screen, op, index))
    except DeliveryUnknown:
        return _public(require_change(db, show, screen, op))
    return inspect_change(db, show, screen, op)
