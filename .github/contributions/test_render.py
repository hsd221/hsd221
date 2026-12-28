import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import render


def calendar(start, counts):
    return sum(counts), [(start + timedelta(days=i), n) for i, n in enumerate(counts)]


class ChartTest(unittest.TestCase):
    def test_public_calendar_uses_cell_ids_and_skips_future_dates(self):
        html = """
        <h2 id="js-contribution-activity-description">1,001
          contributions in 2026</h2>
        <td id="c" data-date="2026-01-03"></td>
        <td data-date="2026-01-01" id="a"></td>
        <td id="b" data-date="2026-01-02"></td>
        <td id="d" data-date="2026-01-04"></td>
        <tool-tip for="a">No contributions on January 1st.</tool-tip>
        <tool-tip for="b">1 contribution on January 2nd.</tool-tip>
        <tool-tip for="c">1,000 contributions on January 3rd.</tool-tip>
        """
        until = date(2026, 1, 3)
        expected = calendar(date(2026, 1, 1), [0, 1, 1000])
        self.assertEqual(render.parse_calendar(html, until), expected)
        with self.assertRaises(ValueError):
            render.parse_calendar(html.replace("1,000 contributions", "error"), until)
        with self.assertRaises(ValueError):
            render.parse_calendar("<html></html>", until)

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "assets").mkdir()
        self.readme = self.root / "README.md"
        self.original = f'正文\n<img {render.IMAGE}旧说明">\n'
        self.readme.write_text(self.original, encoding="utf-8")

    def draw(self, year, counts):
        start = date(year, 1, 1)
        until = start + timedelta(days=len(counts) - 1)
        render.update(calendar(start, counts), until, self.root)
        texts = []
        for theme in ("light", "dark"):
            chart = self.root / "assets" / f"contributions-{theme}.svg"
            svg = ElementTree.parse(chart).getroot()
            texts.append(svg.findtext("{*}desc"))
            self.assertEqual(len(svg.findall(".//{*}rect[@fill='#FFFA00']")), 1)
        self.assertEqual(texts[0], texts[1])
        return self.readme.read_text(encoding="utf-8"), texts[0]

    def test_new_year_and_first_contribution(self):
        alt, desc = self.draw(2027, [0])
        self.assertIn("2027-01-01 至 2027-01-01，共 0 次", alt)
        self.assertIn("Monthly totals: 0.", desc)
        self.assertIn("Peak: —.", desc)
        _, desc = self.draw(2027, [0, 1])
        self.assertIn("1 active day.", desc)
        self.assertIn("Longest streak: 1 day.", desc)

    def test_leap_day_streak_tie_and_repeat(self):
        counts = [0] * 57 + [7, 15, 15, 3, 0]
        alt, desc = self.draw(2024, counts)
        self.assertIn("40 次 GitHub 贡献，活跃 4 天", alt)
        self.assertIn("Monthly totals: 0, 37, 3.", desc)
        self.assertIn("Longest streak: 4 days. Peak: 15 on Feb 28.", desc)
        self.assertEqual(self.draw(2024, counts), (alt, desc))
        self.assertTrue(alt.startswith('正文\n<img ' + render.IMAGE))

    def test_all_months_and_large_counts(self):
        counts = [0] * 365
        for month, name in enumerate(render.MONTHS, 1):
            counts[date(2025, month, 1).timetuple().tm_yday - 1] = month * 1000
            _, desc = self.draw(2025, counts)
            self.assertIn(f"Peak: {month * 1000} on {name} 1.", desc)

    def test_invalid_responses_do_not_replace_files(self):
        start = date(2026, 1, 1)
        for counts in ([1], [1, -1], [1, 2, 3]):
            with self.assertRaises(ValueError):
                render.update(calendar(start, counts), date(2026, 1, 2), self.root)
        total, entries = calendar(start, [1, 2])
        with self.assertRaises(ValueError):
            render.update((total + 1, entries), date(2026, 1, 2), self.root)
        entries[1] = (start, 2)
        with self.assertRaises(ValueError):
            render.update((total, entries), date(2026, 1, 2), self.root)
        self.assertEqual(self.readme.read_text(encoding="utf-8"), self.original)
        self.assertEqual(list((self.root / "assets").iterdir()), [])
