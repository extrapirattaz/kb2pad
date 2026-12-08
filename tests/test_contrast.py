"""Every text / background pair the interface draws meets WCAG 2.x AA for normal text (4.5:1)."""
from kb2pad.app import TEXT_PAIRS


def luminance(colour):
    rgb = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(fg, bg):
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_pairs_meet_wcag_aa():
    weak = [(fg, bg, round(ratio(fg, bg), 2)) for fg, bg in TEXT_PAIRS if ratio(fg, bg) < 4.5]
    assert not weak, weak
