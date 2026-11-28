from dataclasses import dataclass

from screen.rows import pixels_for, read_rows
from screen.slots import read_slots


@dataclass(frozen=True)
class ScreenSnapshot:
    show: str
    screen: str
    font: str
    epoch: int
    accepting: bool
    active_change: str | None
    slots: list
    rows: list[dict]

    def as_dict(self):
        return {
            'show': self.show, 'screen': self.screen, 'font': self.font, 'epoch': self.epoch,
            'accepting': self.accepting, 'active_change': self.active_change, 'slots': self.slots,
            'rows': self.rows,
        }

    def visible(self):
        return {row['row']: row['pixels'] for row in self.rows}


def render_visible_rows(table, rows):
    return [
        {'row': row.row, 'text': row.text, 'refs': list(row.refs), 'writes': row.writes,
         'pixels': [list(glyph) for glyph in pixels_for(table, row.refs)]}
        for row in rows
    ]


def capture_screen(db, show, screen):
    table = read_slots(db, show, screen)
    return ScreenSnapshot(
        show, screen, table.font, table.epoch, table.accepting, table.active_change, table.as_list(),
        render_visible_rows(table, read_rows(db, show, screen)),
    )
