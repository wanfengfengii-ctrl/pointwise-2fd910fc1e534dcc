from control.storage import BusinessError


Glyph = tuple[str, ...]


def parse_glyph(value, rows, columns, **location):
    if not isinstance(value, list) or len(value) != rows:
        raise BusinessError('invalid_glyph_height', height=rows, **location)
    for index, line in enumerate(value):
        if not isinstance(line, str) or len(line) != columns:
            raise BusinessError('invalid_glyph_width', pixel_row=index, width=columns, **location)
        for column, bit in enumerate(line):
            if bit not in '01':
                raise BusinessError('invalid_pixel', pixel_row=index, pixel_column=column, **location)
    return tuple(value)


def same_pixels(left: Glyph | None, right: Glyph | None):
    return left == right
