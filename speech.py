"""Spell numbers out as words for the podcast script.

The voice gets raw text and sets its pace from the number of characters, so "28,344" is given far
too little time and comes out rushed or garbled. Words are read at the right pace.
"""
import re

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
        "sixteen seventeen eighteen nineteen").split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
ORDINAL = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
           "nine": "ninth", "twelve": "twelfth"}
MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December|"
          "Jan\\.?|Feb\\.?|Aug\\.?|Sept?\\.?|Oct\\.?|Nov\\.?|Dec\\.?")
SCALE = {"k": "thousand", "m": "million", "b": "billion", "bn": "billion", "t": "trillion", "tn": "trillion"}
MONEY = {"$": ("dollar", "dollars", "cent", "cents"), "€": ("euro", "euros", "cent", "cents"),
         "£": ("pound", "pounds", "penny", "pence")}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11,
         "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XXIII": 23}
# After an amount, these mean it stands alone ("$5 million in aid"), not before a noun ("a $5 million fine").
ALONE = set("""a about across after against ago an and annually any are as at back because been before being between but by
can could did do does down during each earlier every for from had has have he if in including into is it its just last later
less may might monthly more most next not of off on or out over per plus rather she should since so than that the their there
these they this those through to today toward towards under until up upon via was we were when where which while who whose
will with within without worth would yearly yesterday""".split())
N = r"\d{1,3}(?:,\d{3})+|\d+"          # whole number, with or without commas


def cardinal(n):
    n = int(n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{ONES[n // 100]} hundred" + (f" {cardinal(n % 100)}" if n % 100 else "")
    for size, name in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            return f"{cardinal(n // size)} {name}" + (f" {cardinal(n % size)}" if n % size else "")


def ordinal(n):
    head, sep, last = re.fullmatch(r"(.*?)([ -]?)([a-z]+)", cardinal(n)).groups()
    last = ORDINAL.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return head + sep + last


def year(n):
    n = int(n)
    hi, lo = divmod(n, 100)
    if n % 1000 < 10:                       # 2000-2009
        return cardinal(n)
    return f"{cardinal(hi)} " + ("hundred" if lo == 0 else f"oh {ONES[lo]}" if lo < 10 else cardinal(lo))


def _plural(words):
    return words[:-1] + "ies" if words.endswith("y") else words + ("es" if words.endswith("x") else "s")


def number(s):
    """'1,200' / '3.5' / '007' as words."""
    whole, _, frac = s.replace(",", "").partition(".")
    if not frac and len(whole) > 1 and whole[0] == "0" or len(whole) > 15:
        return " ".join(ONES[int(d)] for d in whole)
    return cardinal(whole or 0) + (" point " + " ".join(ONES[int(d)] for d in frac) if frac else "")


def _is_year(s):
    return re.fullmatch(r"1[1-9]\d\d|20\d\d", s) is not None


def _num_or_year(s):
    return year(s) if _is_year(s) else number(s)


def _money(m):
    sym, amount, scale, after = m["sym"], m["amt"], m["scale"], m["after"]
    one, many, cent, cents = MONEY[sym]
    word = SCALE.get((scale or "").lower(), scale or "")
    # "a $5 million fine" takes the singular; "$5 million in aid" the plural.
    nxt = re.match(r"(?: |-)([A-Za-z][\w'’-]*)", after)
    # Past participles too: "$1.2 billion awarded to...".
    modifier = bool(nxt) and nxt[1].lower() not in ALONE and not nxt[1].lower().endswith("ed")
    whole, _, frac = amount.replace(",", "").partition(".")
    if not word and len(frac) == 2:
        parts = [f"{cardinal(whole)} {one if int(whole) == 1 else many}"] if int(whole) else []
        if int(frac):
            parts.append(f"{cardinal(frac)} {cent if int(frac) == 1 else cents}")
        return " and ".join(parts) or f"zero {many}"
    unit = one if modifier or (amount == "1" and not word) else many
    return " ".join(x for x in (number(amount), word, unit) if x)


def _range(m):
    a, b = m[1], m[2]
    if _is_year(a) and len(b) == 2:          # 2024-25
        return f"{year(a)} to {cardinal(b)}"
    return f"{_num_or_year(a)} to {_num_or_year(b)}"


def _clock(m):
    h, mins = int(m[1]), int(m[2])
    half = bool(m[3])
    tail = "" if mins == 0 and half else " o'clock" if mins == 0 else f" oh {ONES[mins]}" if mins < 10 else f" {cardinal(mins)}"
    return cardinal(h) + tail + (m[3] or "")


def _roman(fmt):
    return lambda m: f"{m[1]} {fmt(ROMAN[m[2]])}" if m[2] in ROMAN else m[0]


_R = "(" + "|".join(sorted(ROMAN, key=len, reverse=True)) + r")\b"
# Order matters: specific shapes first, then whatever plain numbers are left.
RULES = [(re.compile(p), f) for p, f in (
    (r"(?<=\d)[\u2010-\u2015\u2212](?=\d)", lambda m: "-"),
    (r"\b(Act|Wars?|Title|Part|Chapter|Phase|Type|Class|Article|Super Bowl|Volume) " + _R, _roman(cardinal)),
    (r"\b(Charles|Elizabeth|Henry|George|William|Edward|Louis|Philip|James|Richard|Leo|Francis|Benedict|Pius|Paul|John|"
     r"Nicholas|Frederick|Felipe|Harald) (?!I\b|V\b|X\b)" + _R, _roman(lambda n: f"the {ordinal(n)}")),
    (r"(?P<sym>[$€£])(?P<amt>(?:" + N + r")(?:\.\d+)?)(?:(?:[ -])?(?P<scale>(?i:thousand|million|billion|trillion|bn|tn|[kmbt]))\b)?"
     r"(?=(?P<after>.{0,40}))", _money),
    (r"\b9/11\b", lambda m: "nine eleven"),
    (r"\b24/7\b", lambda m: "twenty-four seven"),
    (r"\b911\b(?! (?:people|votes|deaths|cases))", lambda m: "nine one one"),
    (r"\b1/2\b", lambda m: "one half"),
    (r"\b(1?\d)/([3-9])\b", lambda m: f"{cardinal(m[1])} {'quarter' if m[2] == '4' else ordinal(m[2])}{'' if m[1] == '1' else 's'}"),
    (r"\b(\d{1,2}):([0-5]\d)(?!:|\d)( ?(?:[ap]\.m\.|[AaPp][Mm]\b))?", _clock),
    (r"\b(" + MONTHS + r") (\d{1,2})-(\d{1,2})\b", lambda m: f"{m[1]} {ordinal(m[2])} to {ordinal(m[3])}"),
    (r"\b(" + MONTHS + r") (\d{1,2})(?:st|nd|rd|th)?\b(?!,\d|[.:%]\d| percent)", lambda m: f"{m[1]} {ordinal(m[2])}"),
    (r"\b(\d{1,2}) (" + MONTHS + r")\b(?= \d{4}|[,.;]|$)", lambda m: f"the {ordinal(m[1])} of {m[2]}"),
    (r"\b(" + N + r")(?:st|nd|rd|th)\b", lambda m: ordinal(m[1].replace(",", ""))),
    (r"\b((?:1[1-9]|20)\d0)'?s\b", lambda m: _plural(year(m[1])) if m[1] != "2000" else "two thousands"),
    (r"(?<![\w.,])['’]?([2-9]0)s\b", lambda m: _plural(cardinal(m[1]))),
    (r"\bNos?\. ?(?=\d)", lambda m: "number "),
    (r"\bK-(\d+)\b", lambda m: f"K through {cardinal(m[1])}"),
    (r"(\d)°\s?([FC])\b", lambda m: f"{m[1]} degrees {'Fahrenheit' if m[2] == 'F' else 'Celsius'}"),
    (r"(\d) ?%", lambda m: f"{m[1]} percent"),
    (r"(?<![\w.,-])((?:" + N + r")(?:\.\d+)?)-((?:" + N + r")(?:\.\d+)?)(?![\d-])", _range),
    (r"\b(" + N + r")(?:\.(\d+))?([kKMB]|bn|tn)\b", lambda m: f"{number(m[1] + ('.' + m[2] if m[2] else ''))} {SCALE[m[3].lower()]}"),
    (r"\b([A-Z][A-Za-z]*)-(\d+)", lambda m: f"{m[1]} {number(m[2])}"),                     # COVID-19, F-35
    (r"(?<=[A-Za-z])(\d+)(?=([A-Za-z])?)", lambda m: f" {number(m[1])}" + (" " if m[2] else "")),                                  # G7, H5N1
    (r"(?<=\d)(?=[A-Z])", lambda m: " "),
    (r"(?<![\w.,])[-\u2212](?=\d)", lambda m: "minus "),
    (r"\b(?:" + N + r")\.\d+|(?<![\w.])\.\d+", lambda m: number(m[0])),
    # A bare four-digit number in this range is a year unless it is counting something.
    (r"\b(1[1-9]\d\d|20\d\d)\b(?! (?:people|votes|troops|dollars|miles|jobs|cases|deaths|homes|workers|members|times|percent)\b|,\d)",
     lambda m: year(m[1])),
    (N, lambda m: number(m[0])),
)]


def spell_numbers(text):
    """Every number in the text as words, in American style."""
    for rx, fn in RULES:
        text = rx.sub(fn, text)
    text = re.sub(r"(?<=[a-z]) {2,}(?=[a-z])", " ", text)
    # A number that opened a sentence now needs a capital.
    first = "|".join(ONES + TENS[2:])
    return re.sub(r"(^|[.!?] )(" + first + r")\b", lambda m: m[1] + m[2].capitalize(), text, flags=re.M)
