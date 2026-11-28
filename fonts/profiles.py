from dataclasses import dataclass

from control.storage import BusinessError, identifier, integer, object_value
from fonts.glyphs import Glyph, parse_glyph


@dataclass(frozen=True)
class ScreenProfile:
    id: str
    rows: int
    slots: int
    glyph_rows: int
    glyph_cols: int
    builtins: dict[str, Glyph]

    def as_dict(self):
        return {
            'id': self.id, 'rows': self.rows, 'slots': self.slots,
            'glyph_rows': self.glyph_rows, 'glyph_cols': self.glyph_cols,
            'builtins': {char: list(pixels) for char, pixels in self.builtins.items()},
        }


def character(value, field='char'):
    if not isinstance(value, str) or len(value) != 1 or 0xD800 <= ord(value) <= 0xDFFF:
        raise BusinessError('invalid_character', field=field)
    return value


def parse_screen_profile(data):
    data = object_value(data, 'profile')
    profile_id = identifier(data.get('id'), 'profile.id')
    rows = integer(data.get('rows'), 'profile.rows', 1)
    slots = integer(data.get('slots'), 'profile.slots', 0)
    glyph_rows = integer(data.get('glyph_rows'), 'profile.glyph_rows', 1)
    glyph_cols = integer(data.get('glyph_cols'), 'profile.glyph_cols', 1)
    builtins = {
        character(char, 'profile.builtins'): parse_glyph(pixels, glyph_rows, glyph_cols, char=char)
        for char, pixels in object_value(data.get('builtins'), 'profile.builtins').items()
    }
    return ScreenProfile(profile_id, rows, slots, glyph_rows, glyph_cols, builtins)


def builtin_glyph(profile, char):
    if char not in profile.builtins:
        raise BusinessError('unknown_builtin', char=char)
    return profile.builtins[char]
