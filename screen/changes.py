import json
from dataclasses import asdict, dataclass

from control.storage import BusinessError, canonical, integer, write_transaction
from screen.rows import repoint_row
from screen.slots import read_slots, write_slot
from screen.snapshots import capture_screen


@dataclass(frozen=True)
class ScreenStep:
    index: int
    action: dict
    snapshot: dict


def install_screen_change_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS device_changes (
        show TEXT NOT NULL REFERENCES screen_devices(show), screen TEXT NOT NULL, op TEXT NOT NULL,
        request TEXT NOT NULL, status TEXT NOT NULL, plan TEXT NOT NULL, progress INTEGER NOT NULL,
        reason TEXT, PRIMARY KEY (show, screen, op))''')
    db.execute('''CREATE TABLE IF NOT EXISTS device_steps (
        show TEXT NOT NULL, screen TEXT NOT NULL, op TEXT NOT NULL, step INTEGER NOT NULL,
        body TEXT NOT NULL, PRIMARY KEY (show, screen, op, step),
        FOREIGN KEY (show, screen, op) REFERENCES device_changes(show, screen, op))''')


def _plan_steps(initial, target):
    return [
        {"slot": index, "pixels": None if desired is None else list(desired)}
        for index, (loaded, desired) in enumerate(zip(initial, target, strict=True))
        if loaded != desired
    ]


def _device_order(db, show, screen, op):
    return db.execute('SELECT * FROM device_changes WHERE show = ? AND screen = ? AND op = ?', (
        show, screen, op
    )).fetchone()


def read_screen_change(db, show, screen, op):
    row = _device_order(db, show, screen, op)
    if row is None:
        return None
    request = json.loads(row['request'])
    return {
        'show': show, 'screen': screen, 'op': op, 'target': request['target'],
        'base_epoch': request['base_epoch'], 'status': row['status'],
        'next': row['progress'], 'total': len(json.loads(row['plan'])), 'reason': row['reason'],
    }


def _finish(db, show, screen, op, request, progress):
    actual = read_slots(db, show, screen)
    if (actual.as_list() != request['slots'] or actual.active_change != op
            or actual.epoch != request['base_epoch'] or not actual.accepting):
        raise BusinessError('device_result_not_verified', 409, op=op)
    db.execute('''UPDATE screen_devices SET font = ?, epoch = ?, active_change = NULL
        WHERE show = ? AND screen = ?''', (request['target'], actual.epoch + 1, show, screen))
    db.execute('''UPDATE device_changes SET status = 'completed', progress = ?
        WHERE show = ? AND screen = ? AND op = ?''', (progress, show, screen, op))


def submit_screen_change(db, show, screen, op, base_epoch, target):
    request = {'base_epoch': base_epoch, 'target': target.id, 'slots': target.as_dict()['slots']}
    body = canonical(request)
    with write_transaction(db):
        existing = _device_order(db, show, screen, op)
        if existing is not None:
            if body != existing['request']:
                raise BusinessError('device_change_conflict', 409, op=op)
            return read_screen_change(db, show, screen, op)
        actual = read_slots(db, show, screen)
        if (actual.profile != target.profile or actual.epoch != base_epoch
                or actual.active_change is not None or not actual.accepting):
            raise BusinessError('device_not_ready_for_change', 409, op=op)
        plan = _plan_steps(actual.slots, target.slots)
        db.execute("INSERT INTO device_changes VALUES (?, ?, ?, ?, ?, ?, 0, NULL)", (
            show, screen, op, body, "pending", canonical(plan)
        ))
        db.execute("UPDATE screen_devices SET active_change = ? WHERE show = ? AND screen = ?", (op, show, screen))
        if not plan:
            _finish(db, show, screen, op, request, 0)
        return read_screen_change(db, show, screen, op)


def commit_step(db, show, screen, op, index):
    index = integer(index, 'step', 0)
    with write_transaction(db):
        order = _device_order(db, show, screen, op)
        if order is None:
            raise BusinessError('device_change_not_found', 404, op=op)
        if index < order['progress'] or order['status'] != 'pending':
            return read_screen_change(db, show, screen, op)
        if index != order['progress']:
            raise BusinessError('unexpected_change_step', 409, op=op, step=index)
        plan = json.loads(order['plan'])
        action = plan[index]
        before = capture_screen(db, show, screen)
        if before.active_change != op:
            raise BusinessError('device_change_inactive', 409, op=op)
        if 'slot' in action:
            write_slot(db, show, screen, action['slot'], action['pixels'])
        else:
            repoint_row(db, show, screen, action['row'], action['source'], action['destination'])
        after = capture_screen(db, show, screen)
        progress = index + 1
        if progress == len(plan):
            _finish(db, show, screen, op, json.loads(order['request']), progress)
            after = capture_screen(db, show, screen)
        else:
            db.execute('UPDATE device_changes SET progress = ? WHERE show = ? AND screen = ? AND op = ?', (
                progress, show, screen, op
            ))
        step = ScreenStep(index, action, after.as_dict())
        db.execute('INSERT INTO device_steps VALUES (?, ?, ?, ?, ?)', (
            show, screen, op, index, canonical(asdict(step))
        ))
        return read_screen_change(db, show, screen, op)


def read_step(db, show, screen, op, index):
    row = db.execute('SELECT body FROM device_steps WHERE show = ? AND screen = ? AND op = ? AND step = ?', (
        show, screen, op, index
    )).fetchone()
    if row is None:
        raise BusinessError('step_not_found', 404, op=op, step=index)
    return ScreenStep(**json.loads(row['body']))


def list_steps(db, show, screen, op):
    order = read_screen_change(db, show, screen, op)
    count = 0 if order is None else order['next']
    return [asdict(read_step(db, show, screen, op, index)) for index in range(count)]
