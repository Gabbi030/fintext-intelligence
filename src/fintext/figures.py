"""Offline charts. Use the bundled Latin font and render only aggregate series."""
from datetime import date

from matplotlib import dates
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

INK, TEAL, GOLD, GREY = "#163451", "#007E79", "#D76532", "#536B7B"


def chart(title, subtitle, ylabel, xlabel):
    fig = Figure(figsize=(10, 5.4), dpi=160, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes([.105, .16, .855, .59])
    fig.text(.045, .92, title, color=INK, size=20, weight="bold")
    fig.text(.045, .855, subtitle, color=GREY, size=11)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#DFE7EB")
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=8, colors=GREY)
    ax.set_ylabel(ylabel, color=GREY, labelpad=10)
    ax.set_xlabel(xlabel, color=GREY, labelpad=10)
    return fig, ax


def bars(ax, labels, series):
    for i, (name, values, color) in enumerate(series):
        width = .64 / len(series)
        centers = [j + (i - (len(series)-1)/2)*width for j in range(len(labels))]
        items = ax.bar(centers, values, width*.94, label=name, color=color)
        ax.bar_label(items, padding=4, color=INK, weight="bold")
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylim(0, max(1, ax.get_ylim()[1]*1.12))
    if len(series) > 1:
        ax.legend(frameon=False, ncols=len(series), loc="lower right", bbox_to_anchor=(1, 1))


def draw(results, folder, *, mock=False):
    folder.mkdir(parents=True, exist_ok=False)
    names = []

    def save(fig, name):
        with (folder / (name + ".png")).open("xb") as stream:
            fig.savefig(stream, format="png")
        names.append(name)
        fig.clear()

    if results.get("daily"):
        rows = results["daily"]
        fig, ax = chart("Daily discussion volume", "Cleaned documents by recorded date  /  no timezone conversion",
                        "Documents", "Recorded date")
        x = [date.fromisoformat(r["day"]) for r in rows]
        y = [r["comments"] for r in rows]
        ax.bar(x, y, color=TEAL, label="Comments")
        ax.bar(x, [r["posts"] for r in rows], bottom=y, color=INK, label="Posts")
        for d, r in zip(x, rows):
            ax.annotate(str(r["total"]), (d, r["total"]), (0, 6), textcoords="offset points",
                        ha="center", weight="bold", color=INK)
        ax.xaxis.set_major_locator(dates.DayLocator(interval=max(1, len(rows)//10)))
        ax.xaxis.set_major_formatter(dates.DateFormatter("%b %d"))
        ax.set_ylim(0, max(r["total"] for r in rows)*1.18)
        ax.legend(frameon=False, ncols=2, loc="upper left")
        save(fig, "daily")
    if results.get("retention"):
        rows = sorted(results["retention"], key=lambda r: ["post","comment","all"].index(r["kind"]))
        fig, ax = chart("From raw records to cleaned texts", "The total combines posts and comments",
                        "Records", "Text type")
        bars(ax, [{"post": "Posts", "comment": "Comments", "all": "Total"}[r["kind"]] for r in rows],
             [("Raw", [r["original"] for r in rows], INK), ("Cleaned", [r["kept"] for r in rows], TEAL)])
        save(fig, "retention")
    if results.get("labels"):
        rows = [r for r in results["labels"] if r["dimension"] == "stance_llm"]
        source = "Synthetic mock outputs" if mock else "Input prediction records"
        fig, ax = chart("Predicted stance", source + "  /  one per document",
                        "Unique predictions", "Model label")
        bars(ax, [r["category"].title() for r in rows], [("Predicted", [r["n"] for r in rows], INK)])
        save(fig, "stance")
    if results.get("review"):
        rows = [r for r in results["review"] if r["dimension"] == "stance"]
        rows.sort(key=lambda r: -r["predicted"])
        fig, ax = chart("Review workload by predicted stance",
                        "Queued documents are a subset of predictions  /  queue entry does not establish an error",
                        "Documents", "Model label")
        bars(ax, [r["category"].title() for r in rows],
             [("Predicted", [r["predicted"] for r in rows], INK),
              ("Queued", [r["queued"] for r in rows], GOLD)])
        save(fig, "review")
    return names
