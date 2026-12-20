"""Run with: .venv/bin/python test_speech.py"""
from speech import spell_numbers

CASES = {
    "voted 205-216 to reject": "voted two hundred five to two hundred sixteen to reject",
    "passed 98-1 and 415-5.": "passed ninety-eight to one and four hundred fifteen to five.",
    "a 405–7 vote": "a four hundred five to seven vote",
    "an $83.3 million verdict": "an eighty-three point three million dollar verdict",
    "about $1.15 trillion, or": "about one point one five trillion dollars, or",
    "over $200 million from investors": "over two hundred million dollars from investors",
    "Reaches $400K Settlement": "Reaches four hundred thousand dollar Settlement",
    "Rejects $1.15 Trillion Defense Bill": "Rejects one point one five Trillion dollar Defense Bill",
    "the $1.2 billion awarded to schools": "the one point two billion dollars awarded to schools",
    "more than $600,000. Second": "more than six hundred thousand dollars. Second",
    "costs $3.50 or $1": "costs three dollars and fifty cents or one dollar",
    "£2bn in aid": "Two billion pounds in aid",
    "507,881 people": "Five hundred seven thousand eight hundred eighty-one people",
    "28,344 migrants": "Twenty-eight thousand three hundred forty-four migrants",
    "Saturday, December 19, 2026.": "Saturday, December nineteenth, twenty twenty-six.",
    "on June 25, where": "on June twenty-fifth, where",
    "in May 2024 and": "in May twenty twenty-four and",
    "on 16 December 2025": "on the sixteenth of December twenty twenty-five",
    "the 1930s or 1954": "the nineteen thirties or nineteen fifty-four",
    "in 2008, 1905, 1900, 2000 and 2010": "in two thousand eight, nineteen oh five, nineteen hundred, two thousand and twenty ten",
    "the 2024-25 season": "the twenty twenty-four to twenty-five season",
    "his 20s in the '90s": "his twenties in the nineties",
    "the 15-year-old girl": "the fifteen-year-old girl",
    "2000 people": "Two thousand people",
    "near 19th Avenue": "near nineteenth Avenue",
    "the 3rd Circuit and 102nd": "the third Circuit and one hundred second",
    "K-12 schools after COVID-19": "K through twelve schools after COVID nineteen",
    "F-35 jets, G7 and H5N1": "F thirty-five jets, G seven and H five N one",
    "3.5 percent, 0.5% and 10.25%": "Three point five percent, zero point five percent and ten point two five percent",
    "at 5:30 p.m. and 9:05": "at five thirty p.m. and nine oh five",
    "the No. 1 issue": "the number one issue",
    "the 9/11 attacks, a 911 call": "the nine eleven attacks, a nine one one call",
    "2/3 of 1/2": "Two thirds of one half",
    "Transparency Act II passed": "Transparency Act two passed",
    "King Charles III and Pope Leo XIV": "King Charles the third and Pope Leo the fourteenth",
    "down to -5 degrees": "down to minus five degrees",
    "nearly 1.2 million": "nearly one point two million",
    "ages 6-11": "ages six to eleven",
    "No numbers here, US officials said.": "No numbers here, US officials said.",
}
bad = [(a, want, got) for a, want in CASES.items() if (got := spell_numbers(a)) != want]
for a, want, got in bad:
    print(f"FAIL {a!r}\n  want {want!r}\n  got  {got!r}")
print(f"{len(CASES) - len(bad)}/{len(CASES)} passed")
raise SystemExit(bool(bad))
