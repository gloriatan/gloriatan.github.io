"""Recompute the locked, single-reviewer scores. Does not generate answers."""
from html.parser import HTMLParser
from pathlib import Path

class Scores(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.active = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        self.active = tag == "td"

    def handle_endtag(self, tag):
        self.active = False

    def handle_data(self, text):
        if self.active:
            self.rows[-1].append(text)

parser = Scores()
parser.feed(Path(__file__).with_name("index.html").read_text(encoding="utf-8"))
rows = parser.rows[1:]
assert len(rows) == 6
for side in (0, 1):
    def counts(row):
        errors, ratio, misses = [s.split("→")[side] for s in row[1:]]
        good, total = ratio.split("/")
        return tuple(map(int, (errors, good, total, misses)))

    actual = tuple(map(sum, zip(*(counts(r) for r in rows[:-1]))))
    assert actual == counts(rows[-1])
    print(("old", "new")[side], actual)
