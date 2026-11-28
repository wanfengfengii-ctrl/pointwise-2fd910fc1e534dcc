from dataclasses import dataclass

from control.orders import ShowOrder, find_show, read_show
from control.storage import BusinessError, DeliveryUnknown, write_transaction
from fonts.coverage import check_coverage
from fonts.revisions import read_revision
from program.freeze import read_frozen_sheet
from program.requirements import collect_character_uses
from screen.slots import load_initial_slots, read_slots


@dataclass(frozen=True)
class OpeningResult:
    order: ShowOrder

    def as_dict(self):
        return self.order.as_dict()


def check_readiness(db, sheet_id, profile):
    sheet = read_frozen_sheet(db, sheet_id)
    font = read_revision(db, sheet.revision)
    if profile != sheet.profile or profile != font.profile.id:
        raise BusinessError('profile_mismatch', 409, requested=profile, frozen=sheet.profile)
    check_coverage(collect_character_uses(sheet.timeline), font.profile, font.characters)
    return sheet, font


def open_show(db, delivery, show, screen, sheet_id, profile):
    with write_transaction(db):
        order = find_show(db, show)
        if order is not None:
            if (order.screen, order.sheet, order.profile) != (screen, sheet_id, profile):
                raise BusinessError('opening_conflict', 409, show=show)
            if order.status != 'opening':
                return OpeningResult(order)
        sheet, font = check_readiness(db, sheet_id, profile)
        if order is None:
            occupied = db.execute("SELECT show FROM show_orders WHERE screen = ? AND status != 'closed'", (screen,)).fetchone()
            if occupied is not None:
                raise BusinessError('screen_in_use', 409, screen=screen, show=occupied['show'])
            db.execute("INSERT INTO show_orders VALUES (?, ?, ?, ?, ?, 0, 'opening')", (
                show, screen, sheet.id, profile, font.id
            ))
    try:
        delivery.deliver('load', (show, screen), lambda: load_initial_slots(db, show, screen, font))
    except DeliveryUnknown:
        return OpeningResult(read_show(db, show, screen))
    with write_transaction(db):
        order = read_show(db, show, screen)
        if order.status == 'opening':
            actual = read_slots(db, show, screen)
            if (actual.profile, actual.font, actual.epoch, actual.slots) != (font.profile, font.id, 0, font.slots):
                raise BusinessError('initial_load_not_verified', 409, show=show)
            db.execute("UPDATE show_orders SET status = 'open' WHERE show = ?", (show,))
        return OpeningResult(read_show(db, show, screen))
