from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch


PROJECT_TASKS = [
    ("Requirements and project planning", 1, 2, "Planning"),
    ("System architecture and database design", 2, 2, "Backend"),
    ("Data preparation and feature engineering", 2, 3, "Data and ML"),
    ("Demand models and evaluation", 4, 4, "Data and ML"),
    ("Backend APIs and redistribution logic", 5, 5, "Backend"),
    ("Dashboard and frontend development", 7, 4, "Frontend"),
    ("Model monitoring and validation", 8, 4, "Data and ML"),
    ("System integration", 10, 2, "Integration and QA"),
    ("Testing and security review", 11, 3, "Integration and QA"),
    ("Documentation and deployment", 12, 2, "Delivery"),
]

COLORS = {
    "Planning": "#64748B",
    "Data and ML": "#2563EB",
    "Backend": "#0F766E",
    "Frontend": "#7C3AED",
    "Integration and QA": "#D97706",
    "Delivery": "#DB2777",
}


def main() -> None:
    output_path = Path(__file__).parent / "project_gantt_chart.png"
    labels = [task[0] for task in PROJECT_TASKS]
    fig, ax = plt.subplots(figsize=(13, 7.5))

    for row, (label, start_week, duration, workstream) in enumerate(PROJECT_TASKS):
        ax.barh(
            row,
            duration,
            left=start_week - 0.5,
            height=0.58,
            color=COLORS[workstream],
            edgecolor="white",
            linewidth=1,
        )

    milestone_row = len(PROJECT_TASKS)
    ax.scatter(
        [13.5],
        [milestone_row],
        marker="D",
        s=90,
        color=COLORS["Delivery"],
        zorder=3,
    )
    ax.annotate(
        "Project delivery",
        (13.5, milestone_row),
        xytext=(8, 0),
        textcoords="offset points",
        va="center",
        fontsize=9,
        color="#334155",
    )

    ax.set_yticks(range(len(labels) + 1))
    ax.set_yticklabels(labels + [""])
    ax.invert_yaxis()
    ax.set_xticks(range(1, 14))
    ax.set_xlim(0.5, 14.5)
    ax.set_xlabel("Project week")
    ax.set_title(
        "Smart Bike Demand System",
        loc="left",
        fontsize=17,
        fontweight="bold",
        color="#0F172A",
        pad=18,
    )
    ax.text(
        0,
        1.015,
        "Proposed 13-week plan",
        transform=ax.transAxes,
        fontsize=10,
        color="#64748B",
    )
    ax.set_axisbelow(True)
    ax.grid(axis="x", linestyle="--", linewidth=0.7, color="#CBD5E1")
    ax.tick_params(axis="y", length=0, labelsize=9)
    ax.tick_params(axis="x", colors="#475569")
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#CBD5E1")

    legend_items = [
        Patch(facecolor=color, label=workstream)
        for workstream, color in COLORS.items()
    ]
    ax.legend(
        handles=legend_items,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.19),
        ncol=3,
        frameon=False,
        fontsize=9,
    )

    fig.text(
        0.01,
        0.015,
        "Illustrative sequencing based on the repository's current system scope; "
        "adjust durations and dates to match the approved project plan.",
        fontsize=8,
        color="#64748B",
    )
    fig.tight_layout(rect=(0, 0.06, 1, 0.96))
    fig.savefig(output_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Generated {output_path}")


if __name__ == "__main__":
    main()
