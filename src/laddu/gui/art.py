"""Local vector artwork for high-DPI Qt widgets."""

from pathlib import Path

from PySide6.QtGui import QIcon, QPixmap

MASCOT = Path(__file__).with_name("laddu.svg")
ORANGE = "#ed5c25"
_PATHS = {
    "moon": "M20.9 13.3A9 9 0 0 1 10.7 3.1a9 9 0 1 0 10.2 10.2Z",
    "sun": "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2"
    "M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4",
    "globe": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18"
    "M12 3C6 8 6 16 12 21C18 16 18 8 12 3",
    "bookmark": "M6 3h12v18l-6-4-6 4z",
    "wave": "M2 10v4m5-8v12m5-16v20m5-15v10m5-8v6",
    "mic": "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0m-7 7v4m-3 0h6",
    "stop": "M6 6h12v12H6z",
    "up": "M12 20V4m-7 7 7-7 7 7",
    "sound": "M11 4 5 9H2v6h3l6 5zM15 9q3 3 0 6m3-9q6 6 0 12",
    "silent": "M11 4 5 9H2v6h3l6 5zM16 10l5 5m0-5-5 5",
    "clock": "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2",
    "chip": "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3"
    "M2 9h3m-3 6h3m14-6h3m-3 6h3",
    "screen": "M3 4h18v13H3zM12 17v4m-4 0h8",
    "commands": "M5 6l6 6-6 6m8 0h7",
    "clear": "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7",
    "calendar": "M4 5h16v16H4zM4 10h16M8 3v4m8-4v4",
}


def icon(name: str, color: str = "#544f4a") -> QIcon:
    stroke = 3 if name == "wave" else 2
    fill = color if name == "stop" else "none"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" '
        f'viewBox="0 0 24 24"><path d="{_PATHS[name]}" stroke="{color}" '
        f'fill="{fill}" stroke-width="{stroke}" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>'
    )
    image = QPixmap()
    image.loadFromData(svg.encode(), "SVG")
    return QIcon(image)


def switch(enabled: bool) -> QIcon:
    color = ORANGE if enabled else "#bbb5af"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="54" '
        f'viewBox="0 0 32 18"><rect width="32" height="18" rx="9" fill="{color}"/>'
        f'<circle cx="{23 if enabled else 9}" cy="9" r="7" fill="white"/></svg>'
    )
    image = QPixmap()
    image.loadFromData(svg.encode(), "SVG")
    return QIcon(image)
