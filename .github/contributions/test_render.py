import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

import render


def calendar(start, counts):
    days = [{"date": (start + timedelta(days=i)).isoformat(), "contributionCount": n}
            for i, n in enumerate(counts)]
    return {"totalContributions": sum(counts), "weeks": [
        {"contributionDays": days[i:i + 7]} for i in range(0, len(days), 7)
    ]}


class ChartTest(unittest.TestCase):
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
        invalid = calendar(start, [1, 2])
        invalid["totalContributions"] += 1
        with self.assertRaises(ValueError):
            render.update(invalid, date(2026, 1, 2), self.root)
        invalid = calendar(start, [1, 2])
        invalid["weeks"][0]["contributionDays"][1]["date"] = start.isoformat()
        with self.assertRaises(ValueError):
            render.update(invalid, date(2026, 1, 2), self.root)
        self.assertEqual(self.readme.read_text(encoding="utf-8"), self.original)
        self.assertEqual(list((self.root / "assets").iterdir()), [])
