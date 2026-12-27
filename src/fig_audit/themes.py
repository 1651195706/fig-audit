"""Semantic colors shared by glyphs, edges and editable text."""
_KEYS = "paper ink line primary secondary accent warm violet muted light".split()


def palette(colors):
    return dict(zip(_KEYS, ("#" + c for c in colors.split())))


THEMES = {
    "biopastel": palette("ffffff 17364a 325970 4eb6b0 729fdd e27868 ebb951 9684ca 506f80 eaf4f5"),
    "nature_crisp": palette("ffffff 16272e 29475b 258b83 497cb6 c9553a d99832 766393 455d66 eff4f3"),
    "cell_contrast": palette("ffffff 13223c 203d61 00a888 3271da ed5145 ffaf21 9348c0 435a78 e9f2fc"),
    "print_gray": palette("ffffff 111111 242424 999999 666666 444444 bbbbbb 777777 393939 ececec"),
}
