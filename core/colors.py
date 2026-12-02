import re


_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def _luminance(color):
    if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
        return None

    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
              for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground, background):
    first = _luminance(foreground)
    second = _luminance(background)
    if first is None or second is None:
        return 0.0
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def contrast_text(background, light="#ffffff", dark="#14181f"):
    if _luminance(background) is None:
        return dark
    return max((light, dark), key=lambda color: contrast_ratio(color, background))
