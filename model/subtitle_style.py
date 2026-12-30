from dataclasses import dataclass


@dataclass
class ASSStyle:
    name: str = "Default"

    font_name: str = "Montserrat Black"
    font_size: int = 90

    primary_color: str = "&H20FFFFFF"
    outline_color: str = "&H00000000"
    back_color: str = "&H00000000"

    bold: bool = False
    italic: bool = False

    outline: int = 3
    shadow: int = 1

    alignment: int = 2  # Bottom center
    margin_l: int = 40
    margin_r: int = 40
    margin_v: int = 425  # Puts the text halfway between the center and the bottom

    waiting_brightness: float = 0.8  # Of the words around the spoken one
