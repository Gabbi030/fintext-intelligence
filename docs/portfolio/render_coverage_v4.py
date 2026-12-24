"""Render the two denominators from verified aggregates with the existing chart style."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from render_portfolio import Chart, GREY, MUTED, NAVY, TEAL, fm, rcParams


def render(results):
    chart = Chart(445, "帖子和评论的清洗保留率与预测覆盖率有何差异？",
                  "每行按同类文本计算。左侧以原始记录为分母，右侧以有效任务为分母。")
    panels = [
        (160, "retention", "清洗保留率", "kept", "original", TEAL, "保留 / 原始"),
        (695, "coverage", "预测覆盖率", "predicted", "tasks", NAVY, "唯一预测 / 任务"),
    ]
    for x, metric, title, numerator, denominator, color, formula in panels:
        rows = {row["kind"]: row for row in results[metric]}
        chart.text(x, 169, title, 25, color, True)
        chart.text(x + 458, 169, formula, 19, MUTED, False, "right")
        for i, (kind, label) in enumerate([("post", "帖子"), ("comment", "评论"), ("all", "合计")]):
            row = rows[kind]
            n, total = row[numerator], row[denominator]
            if not 0 <= n <= total or total == 0 or n / total != row[metric]:
                raise ValueError("Check aggregate and denominator")
            y = 233 + 74 * i
            if x == 160:
                chart.text(42, y, label, 24, NAVY, True)
            chart.box(x, y - 12, 211, 24, GREY)
            chart.box(x, y - 12, 211 * n / total, 24, color)
            chart.text(x + 324, y, f"{n / total:.2%}", 24, color, True, "right")
            chart.text(x + 458, y, f"{n} / {total}", 21, NAVY, False, "right")
    chart.box(656, 152, 2, 252, GREY)
    return chart


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font", required=True)
    parser.add_argument("--bold-font", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    for font in (args.font, args.bold_font):
        fm.fontManager.addfont(font)
    rcParams.update({"font.family": fm.FontProperties(fname=args.font).get_name(),
                     "svg.fonttype": "none", "svg.hashsalt": "fintext-07"})
    data = json.loads((ROOT / "reports/round-03/metrics.json").read_bytes())
    if data["unavailable"] or data["excluded_files"] or any(c["status"] == "FAIL" for c in data["checks"]):
        raise ValueError("Review source quality first")
    args.output_dir.mkdir(exist_ok=False, parents=True)
    render(data["results"]).save(args.output_dir, "retention-coverage-v4")
