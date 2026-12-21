"""Les planches d'images légendées qui s'ouvrent à l'écran quand la pipeline demande un choix."""

import subprocess
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont

SIDE = 640  # côté d'une vignette, en pixels


class Tile(NamedTuple):
    image: Path
    mark: str  # ce qu'il faut taper pour désigner l'image
    caption: str
    color: str = "black"


def show(path: Path, rows: list[list[Tile | None]]) -> None:
    """Enregistre la planche dans `path` et l'ouvre. None laisse une case vide."""
    board = Image.new("RGB", (SIDE * max(map(len, rows)), SIDE * len(rows)), "white")
    draw = ImageDraw.Draw(board)
    for row, tiles in enumerate(rows):
        for column, tile in enumerate(tiles):
            if tile:
                x, y = column * SIDE, row * SIDE
                with Image.open(tile.image) as image:
                    board.paste(image.convert("RGB").resize((SIDE, SIDE)), (x, y))
                draw.text((x + 16, y + 8), tile.mark, fill=tile.color, font=ImageFont.load_default(72))
                draw.text((x + 16, y + SIDE - 40), tile.caption, fill=tile.color, font=ImageFont.load_default(24))
    board.save(path)
    subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
