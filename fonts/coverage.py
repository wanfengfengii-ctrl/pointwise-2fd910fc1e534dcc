from dataclasses import asdict, dataclass

from control.storage import BusinessError
from fonts.profiles import ScreenProfile
from program.requirements import CharacterUse


@dataclass(frozen=True)
class CoverageRecord:
    use: CharacterUse
    source: str
    slot: int | None


class MissingGlyph(BusinessError):
    def __init__(self, positions):
        super().__init__('missing_glyph', locations=[asdict(position) for position in positions])


def check_coverage(uses, profile: ScreenProfile, characters):
    records = []
    missing = []
    for use in uses:
        if use.char in profile.builtins:
            records.append(CoverageRecord(use, 'builtin', None))
        elif use.char in characters:
            records.append(CoverageRecord(use, 'slot', characters[use.char]))
        else:
            missing.append(use)
    if missing:
        raise MissingGlyph(missing)
    return tuple(records)
