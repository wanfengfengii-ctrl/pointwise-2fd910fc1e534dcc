from dataclasses import dataclass

from program.timeline import BeatRows


@dataclass(frozen=True)
class CharacterUse:
    beat: int
    row: int
    position: int
    char: str


def collect_character_uses(timeline: tuple[BeatRows, ...]):
    return tuple(
        CharacterUse(batch.beat, row, position, char)
        for batch in timeline
        for row, text in batch.rows
        for position, char in enumerate(text)
    )
