"""Render the portfolio from aggregate metrics only. Output must be a new folder."""

import argparse
import json
from datetime import date
from itertools import pairwise
from pathlib import Path

from matplotlib import font_manager as fm
from matplotlib import rcParams
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle

NAVY, TEAL, AMBER, GREY = "#17324D", "#147D80", "#D99A36", "#E8EDF2"
MUTED, DARK_AMBER = "#496579", "#8B540D"
LABELS = {"bullish": "看多", "bearish": "看空", "neutral": "中性", "unclear": "立场不明"}
WIDTH = 1200


class Chart:
    """Logical pixels, with a shared title and an independent scale for each chart."""

    def __init__(self, height, title, subtitle):
        self.fig = Figure(figsize=(WIDTH / 100, height / 100), dpi=100, facecolor="white")
        FigureCanvasAgg(self.fig)
        self.ax = self.fig.add_axes([0, 0, 1, 1], xlim=(0, WIDTH), ylim=(height, 0))
        self.ax.set_axis_off()
        self.text(42, 48, title, 33, bold=True)
        self.text(42, 95, subtitle, 21, MUTED)
        self.box(42, 126, 1116, 2, GREY)

    def text(self, x, y, value, size=22, color=NAVY, bold=False, align="left"):
        self.ax.text(
            x,
            y,
            str(value),
            va="center",
            ha=align,
            color=color,
            fontsize=size * 0.72,
            fontweight="bold" if bold else "normal",
        )

    def box(self, x, y, w, h, color, radius=0):
        if not w or not h:
            return
        if radius:
            shape = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}")
        else:
            shape = Rectangle((x, y), w, h)
        shape.set_facecolor(color)
        shape.set_edgecolor("none")
        self.ax.add_patch(shape)

    def save(self, out, name):
        self.fig.canvas.draw()
        renderer = self.fig.canvas.get_renderer()
        bounds = []
        for text in self.ax.texts:
            box = text.get_window_extent(renderer)
            if not self.fig.bbox.contains(box.x0, box.y0) or not self.fig.bbox.contains(
                box.x1, box.y1
            ):
                raise ValueError(f"{name}: text outside canvas")
            if any(box.overlaps(other) for other in bounds):
                raise ValueError(f"{name}: overlapping text")
            bounds.append(box)
        for ext in ("svg", "png"):
            with (out / f"{name}.{ext}").open("xb") as stream:
                meta = {"Date": None, "Title": self.ax.texts[0].get_text()} if ext == "svg" else {}
                self.fig.savefig(stream, format=ext, dpi=180, metadata=meta)
        self.fig.clear()


def retention(results):
    rows = {r["kind"]: r for r in results["retention"]}
    c = Chart(
        400,
        "清洗后，帖子和评论各保留了多少？",
        "以各类原始记录为分母，深色部分为保留记录，浅灰部分为未保留记录。",
    )
    for x, title in [(42, "文本类型"), (234, "保留比例"), (858, "清洗后 / 原始"), (1062, "保留率")]:
        c.text(x, 164, title, 19, MUTED)
    for i, (k, label) in enumerate([("post", "帖子"), ("comment", "评论"), ("all", "总体")]):
        r = rows[k]
        y = 218 + i * 68
        c.text(42, y, label, 23, bold=True)
        c.box(234, y - 12, 560, 24, GREY)
        c.box(234, y - 12, 560 * r["retention"], 24, TEAL if i < 2 else NAVY)
        c.text(920, y, f"{r['kept']} / {r['original']}", 23, align="center")
        c.text(1158, y, f"{r['retention']:.2%}", 25, NAVY, True, "right")
    return c


def quality(f, results):
    comments = next(r["kept"] for r in results["retention"] if r["kind"] == "comment")
    c = Chart(
        383,
        "哪些记录需要进一步核对？",
        "左侧按任务计数，右侧按评论计数。两类记录可能重叠，不能合计。",
    )
    for x, title, n, total, unit, note in [
        (
            42,
            "来源代码与目标代码不一致",
            f["code_mismatch"],
            f["task_count"],
            "有效任务",
            "保留两个字段，另核实文本讨论的对象。",
        ),
        (
            616,
            "评论在清洗表中缺少父帖",
            f["parent_missing"],
            comments,
            "清洗后评论",
            "原始层可找到父帖，需保留跨层关联键。",
        ),
    ]:
        c.box(x, 155, 542, 196, "#F2F6F9", 16)
        c.text(x + 26, 194, title, 24, bold=True)
        c.text(x + 26, 252, f"{n / total:.2%}", 38, DARK_AMBER, True)
        c.text(x + 218, 254, f"{n} / {total} 条{unit}", 22)
        c.text(x + 26, 311, note, 20, MUTED)
    return c


def daily(results):
    rows = results["daily"]
    days = [date.fromisoformat(r["day"]) for r in rows]
    if any((b - a).days != 1 for a, b in pairwise(days)):
        raise ValueError("Missing dates require an explicit gap on the time axis")
    peak = max(rows, key=lambda r: r["total"])
    c = Chart(
        480,
        "讨论量集中在哪一天？",
        f"{days[0].year} 年，按原始记录日期汇总清洗后文本，时区未确认。柱顶为当日合计。",
    )
    for x, col, name in [(875, NAVY, "帖子"), (1025, TEAL, "评论")]:
        c.box(x, 39, 18, 18, col)
        c.text(x + 29, 48, name, 21)
    top = ((peak["total"] + 39) // 40) * 40
    for tick in range(0, top + 1, top // 4):
        y = 408 - 226 * tick / top
        c.text(94, y, tick, 19, MUTED, align="right")
        c.box(110, y, 1048, 1.5, GREY)
    c.text(42, 151, "条", 18, MUTED)
    step = 1048 / len(rows)
    for i, (day, r) in enumerate(zip(days, rows)):
        x = 110 + step * (i + 0.5)
        y = 408
        for k, col in [("comments", TEAL), ("posts", NAVY)]:
            h = r[k] * 226 / top
            y -= h
            c.box(x - step * 0.28, y, step * 0.56, h, col)
        c.text(x, y - 20, r["total"], 22, NAVY, True, "center")
        c.text(x, 443, day.strftime("%m/%d"), 20, MUTED, align="center")
    return c


def stance(results):
    rows = [r for r in results["labels"] if r["dimension"] == "stance_llm"]
    total = sum(r["n"] for r in rows)
    c = Chart(
        442,
        "AI 给出的立场标签如何分布？",
        f"分母为 {total} 条去重成功预测。标签来自历史模型输出，不能代表真实市场情绪。",
    )
    for i, r in enumerate(sorted(rows, key=lambda r: -r["n"])):
        y = 183 + i * 69
        c.text(42, y, LABELS[r["category"]], 23, bold=True)
        c.text(173, y, r["category"], 20, MUTED)
        c.box(315, y - 13, 588 * r["n"] / max(t["n"] for t in rows), 26, TEAL)
        c.text(996, y, f"{r['n']} 条", 22, align="right")
        c.text(1158, y, f"{r['share']:.2%}", 24, NAVY, True, "right")
    return c


def review(results):
    rows = [r for r in results["review"] if r["dimension"] == "stance"]
    total = next(r for r in results["review"] if r["dimension"] == "all")
    c = Chart(
        464,
        "哪些预测进入了人工复核队列？",
        f"共 {total['queued']} 条待复核。各组按成功预测数计算待复核率，入队不代表预测错误。",
    )
    for x, col, label in [(210, AMBER, "待复核"), (363, GREY, "未入队")]:
        c.box(x, 158, 18, 18, col)
        c.text(x + 28, 167, label, 20)
    c.text(879, 167, "待复核 / 预测", 19, MUTED, align="center")
    c.text(1158, 167, "组内待复核率", 19, MUTED, align="right")
    unit = 548 / max(r["predicted"] for r in rows)
    for i, r in enumerate(sorted(rows, key=lambda r: -r["predicted"])):
        y = 225 + i * 65
        c.text(42, y, LABELS[r["category"]], 23, bold=True)
        c.box(210, y - 13, r["predicted"] * unit, 26, GREY)
        c.box(210, y - 13, r["queued"] * unit, 26, AMBER)
        c.text(879, y, f"{r['queued']} / {r['predicted']}", 23, align="center")
        c.text(1158, y, f"{r['review_rate']:.2%}", 24, NAVY, True, "right")
    return c


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True, help="Local Chinese font file")
    parser.add_argument("--bold-font", type=Path)
    args = parser.parse_args()
    for font in (args.font, args.bold_font):
        if font:
            fm.fontManager.addfont(str(font))
    rcParams.update(
        {
            "font.family": fm.FontProperties(fname=str(args.font)).get_name(),
            "svg.fonttype": "none",
            "svg.hashsalt": "fintext-portfolio",
        }
    )
    base = Path(__file__).resolve().parents[1]
    m = json.loads((base / "reports/round-03/metrics.json").read_text(encoding="utf-8"))
    if m["unavailable"] or m["excluded_files"] or any(r["status"] == "FAIL" for r in m["checks"]):
        raise ValueError("Review the batch before publishing")
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=False)
    results = m["results"]
    for chart in (retention, daily, stance, review):
        chart(results).save(out, chart.__name__)
    quality(m["facts"], results).save(out, "data-quality-findings")


if __name__ == "__main__":
    main()
