"""从 GitHub 访客可见的年度日历更新个人主页的贡献图。"""

import json
import re
import sys
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# Saira 字形轮廓和字宽，单位为 1/1000 em。无需在 Actions 或浏览器中安装字体。
GLYPHS = json.loads((HERE / "saira.json").read_text(encoding="utf-8"))
IMAGE = 'src="./assets/contributions-light.svg" alt="'


class PublicCalendar(HTMLParser):
    """日历按星期分行，使用单元格 ID 匹配每一天的提示文本。"""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.labels = {}
        self.target = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            key = attrs["id"]
            if key in self.dates:
                raise ValueError("日历单元格 ID 重复")
            self.dates[key] = date.fromisoformat(attrs["data-date"])
        elif tag == "h2" and attrs.get("id") == "js-contribution-activity-description":
            self.target = "total"
        elif tag == "tool-tip":
            self.target = attrs.get("for")

    def handle_data(self, data):
        if self.target:
            self.labels[self.target] = self.labels.get(self.target, "") + data

    def handle_endtag(self, tag):
        if tag in ("h2", "tool-tip"):
            self.target = None

    def count(self, key):
        match = re.match(r"\s*(No|[0-9,]+)\s+contributions?\b", self.labels.get(key, ""))
        if not match:
            raise ValueError(f"无法读取 GitHub 日历计数：{key}")
        value = match.group(1)
        return 0 if value == "No" else int(value.replace(",", ""))


def parse_calendar(html, until):
    parser = PublicCalendar()
    parser.feed(html)
    parser.close()
    days = [(day, parser.count(key)) for key, day in parser.dates.items()
            if date(until.year, 1, 1) <= day <= until]
    return parser.count("total"), sorted(days)


def daily_counts(calendar, until):
    """校验整个自然年的当期数据，防止残缺响应覆盖现有图表。"""
    total, entries = calendar
    expected = date(until.year, 1, 1)
    counts = {}
    for current, count in entries:
        if current != expected or type(count) is not int or count < 0:
            raise ValueError(f"贡献数据异常，预期 {expected}，收到 {current}，计数 {count!r}")
        counts[current] = count
        expected += timedelta(days=1)
    if expected != until + timedelta(days=1) or sum(counts.values()) != total:
        raise ValueError(f"截至 {until} 的贡献日期不完整或总数不符")
    return counts


def text(value, face, x, y, size, gap, color, anchor=0, limit=None):
    glyphs = GLYPHS[face]
    paths = []
    pos = 0
    for char in str(value):
        advance, outline = glyphs[char]
        if outline:
            paths.append(f'<path transform="translate({round(pos)} 0)" d="{outline}"/>')
        pos += advance + gap
    size = float(size)
    if limit:
        size = min(size, limit * 1000 / (pos - gap))
    start = round(x - anchor * (pos - gap) * size / 1000, 2)
    scale = round(size / 1000, 6)
    return (f'<g transform="translate({start} {y}) scale({scale} {-scale})" fill="{color}">\n'
            + "\n".join(paths) + "</g>\n")


def responsive(wide, small):
    return f'<g class="wide">{wide}</g>\n<g class="small">{small}</g>\n'


def draw(until, months, active, longest, peak, dark):
    if dark:
        ink, paper, secondary, rule = "#EDEDED", "#191919", "#B6B6B6", "#404040"
    else:
        ink, paper, secondary, rule = "#161616", "#F4F4F2", "#5C5C5C", "#D9D9D6"
    total = sum(months)
    span = f"{until.year}.01.01 — {until:%m.%d}"
    activity = f"{active} active day" + ("s" if active != 1 else "")
    streak = f"{longest} day" + ("s" if longest != 1 else "")
    values = ", ".join(map(str, months))
    desc = f"{total} contributions across {activity}. Monthly totals: {values}. Longest streak: {streak}. Peak: {peak}."
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1728" height="544" viewBox="0 0 864 272">
<title>GitHub contributions / {until.year}.01.01 – {until:%Y.%m.%d}</title><desc>{desc}</desc>
<style>.small{{display:none}}@media(max-width:540px){{.wide{{display:none}}.small{{display:inline}}}}</style>
<rect width="864" height="272" fill="{paper}"/>
''']
    parts.append(responsive(text(span, "date", 28, 38, 17, 65, secondary),
                            text(span, "date_small", 23, 42, 21, 0, secondary)))
    parts.append(text(total, "total", 22, 124, 103, -22, ink, limit=220))
    parts.append(responsive(
        text("CONTRIBUTIONS", "title", 29, 154, 17, 108, ink)
        + text(activity, "active", 29, 185, 19, 0, secondary),
        text("CONTRIBUTIONS", "title_small", 26, 160, 21, 18, ink)
        + text(activity, "active_small", 26, 191, 24, 0, secondary)))
    parts.append(f'<path d="M262 25v160" stroke="{rule}" stroke-width="1.25"/>\n')
    for y in (51, 101, 151):
        parts.append(f'<path d="M279 {y}H838" stroke="{rule}" stroke-width="1" stroke-dasharray="3 3"/>\n')

    scale = 106 / max(1, max(months))
    for i in range(12):
        x = 300 + 47 * i
        current = i + 1 == until.month
        if i < len(months):
            count = months[i]
            height = max(1, count * scale) if count else 0
            color = ink if current else secondary
            if count:
                parts.append(f'<rect x="{x-14}" y="{151-height:.2f}" width="28" height="{height:.2f}" fill="{color}"/>\n')
            else:
                parts.append(f'<path d="M{x-14} 150h28" stroke="{secondary}" stroke-width="1.8"/>\n')
            y = round(140 - height)
            parts.append(responsive(
                text(count, "count", x, y, 16, 5, ink, 0.5, 43),
                text(count, "count_small", x, y, 24, 0, ink, 0.5, 43) if count else ""))
        if current:
            parts.append(f'<rect x="{x-18}" y="159" width="36" height="28" fill="#FFFA00"/>\n')
        month = f"{i+1:02}"
        color = "#161616" if current else secondary
        parts.append(responsive(text(month, "month", x, 179, 16, 10, color, 0.5),
                                text(month, "month_small", x, 182, 23, 0, color, 0.5)))
    parts.append(f'''<path d="M26 207h812M433 222v33" stroke="{rule}" stroke-width="1.5"/>
<g fill="none" stroke="{ink}" stroke-width="2.5">
<path d="M30 245h7l4-17 6 21 5-13h7"/>
<path d="M463 250v-10m8 10v-17m8 17v-24m8 24v-13" stroke-width="4"/>
</g>
''')
    for x, end, title, value in ((72, 403, "LONGEST STREAK", streak), (502, 837, "PEAK DAY", peak)):
        limit = 133 if x == 72 else 195
        parts.append(responsive(
            text(title, "stat", x, 244, 17, 56, secondary) + text(value, "value", end, 247, 26, 0, ink, 1, limit),
            text(title, "stat_small", x, 245, 21, 16, secondary) + text(value, "value_small", end, 248, 28, 0, ink, 1, limit)))
    return "".join(parts) + "</svg>\n"


def update(calendar, until, root=ROOT):
    days = daily_counts(calendar, until)
    months = [0] * until.month
    active = streak = longest = 0
    for day, count in days.items():
        months[day.month - 1] += count
        if count:
            active += 1
            streak += 1
            longest = max(longest, streak)
        else:
            streak = 0
    top = max(days, key=days.get)
    peak = f"{days[top]} on {MONTHS[top.month-1]} {top.day}" if active else "—"
    peak_cn = f"{top.month} 月 {top.day} 日单日最高 {days[top]} 次" if active else "暂无单日峰值"
    alt = (f"{until.year}-01-01 至 {until}，共 {sum(months)} 次 GitHub 贡献，活跃 {active} 天。"
           f"最长连续 {longest} 天，{peak_cn}。月度贡献数依次为 {'、'.join(map(str, months))}。")
    readme = root / "README.md"
    original = readme.read_text(encoding="utf-8")
    if original.count(IMAGE) != 1:
        raise ValueError("README 中必须有且仅有一处贡献图说明")
    start = original.index(IMAGE) + len(IMAGE)
    end = original.index('"', start, original.index(">", start))
    files = {readme: original[:start] + alt + original[end:]}
    for theme in ("light", "dark"):
        path = root / "assets" / f"contributions-{theme}.svg"
        files[path] = draw(until, months, active, longest, peak, theme == "dark")
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    return alt


if __name__ == "__main__":
    until = date.fromisoformat(sys.argv[1])
    print(update(parse_calendar(sys.stdin.read(), until), until))
