from pathlib import Path

import matplotlib.pyplot as plt
import tensorflow as tf
from matplotlib.patches import Circle, FancyArrowPatch


ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "models_saved" / "dnn.keras"
OUTPUT_PATH = ROOT / "reports" / "figures" / "dnn_architecture.png"

LAYER_COLORS = {
    "input": "#C6DCFA",
    "hidden": "#D8EBD6",
    "output": "#F4CCCC",
}


def _representative_count(size: int) -> int:
    if size == 1:
        return 1
    count = min(size, max(2, round(size**0.5)))
    if size > count and count % 2:
        count -= 1
    return count


def _network_layers(model: tf.keras.Model) -> list[dict[str, object]]:
    input_size = int(model.input_shape[-1])
    input_visible = _representative_count(input_size)
    layers: list[dict[str, object]] = [
        {
            "name": "Input Layer",
            "size": input_size,
            "visible": input_visible,
            "details": f"{input_size} features",
            "kind": "input",
        }
    ]

    model_layers = model.layers
    index = 0
    dense_number = 0
    while index < len(model_layers):
        layer = model_layers[index]
        layer_type = layer.__class__.__name__
        if layer_type == "Normalization":
            index += 1
            continue
        if layer_type != "Dense":
            raise ValueError(f"Unsupported DNN layer in architecture diagram: {layer_type}")

        dense_number += 1
        units = int(layer.get_config()["units"])
        visible = _representative_count(units)
        if units == 1:
            name = "Output Layer"
            details = "1 neuron · linear activation"
            kind = "output"
        else:
            name = f"Hidden Layer {dense_number}"
            details = f"{units} neurons"
            if (
                index + 1 < len(model_layers)
                and model_layers[index + 1].__class__.__name__ == "LeakyReLU"
            ):
                activation_config = model_layers[index + 1].get_config()
                slope = activation_config.get(
                    "negative_slope",
                    activation_config.get("alpha", 0.3),
                )
                details += f"\nLeakyReLU ({slope:g})"
                index += 1
            kind = "hidden"

        layers.append(
            {
                "name": name,
                "size": units,
                "visible": visible,
                "details": details,
                "kind": kind,
            }
        )
        index += 1

    return layers


def _node_positions(
    size: int,
    visible: int,
    x: float,
    vertical_extent: float,
) -> tuple[list[tuple[float, float]], bool]:
    if size == 1:
        y_positions = [0.0]
    elif size > visible:
        upper_count = visible // 2
        step = vertical_extent / (upper_count + 0.5)
        upper_positions = [
            vertical_extent - (index + 0.5) * step
            for index in range(upper_count)
        ]
        y_positions = upper_positions + [-value for value in upper_positions]
    else:
        step = 2 * vertical_extent / (visible - 1)
        y_positions = [
            -vertical_extent + index * step
            for index in range(visible)
        ]

    return [(x, y) for y in y_positions], size > visible


def main() -> None:
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            f"Saved DNN model not found: {MODEL_PATH}. "
            "Train the model first by running ml_engine\\main.py from the project root."
        )

    model = tf.keras.models.load_model(MODEL_PATH)
    layers = _network_layers(model)
    output_path = OUTPUT_PATH
    output_path.parent.mkdir(parents=True, exist_ok=True)

    x_spacing = 2.5
    vertical_extent = 2.8
    node_radius = 0.28
    node_columns = []
    omitted_layers = []
    for index, layer in enumerate(layers):
        nodes, has_omitted = _node_positions(
            size=int(layer["size"]),
            visible=int(layer["visible"]),
            x=index * x_spacing,
            vertical_extent=vertical_extent,
        )
        node_columns.append(nodes)
        omitted_layers.append(has_omitted)

    fig, ax = plt.subplots(figsize=(12, 10))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-1.35, (len(layers) - 1) * x_spacing + 1.35)
    ax.set_ylim(-5.1, 4.2)
    ax.axis("off")

    for source_nodes, target_nodes in zip(node_columns, node_columns[1:]):
        for source in source_nodes:
            for target in target_nodes:
                ax.add_patch(
                    FancyArrowPatch(
                        source,
                        target,
                        arrowstyle="-|>",
                        mutation_scale=7,
                        shrinkA=20,
                        shrinkB=20,
                        linewidth=0.55,
                        color="#333333",
                        alpha=0.9,
                        zorder=1,
                    )
                )

    for index, (layer, nodes, has_omitted) in enumerate(
        zip(layers, node_columns, omitted_layers)
    ):
        x = index * x_spacing
        color = LAYER_COLORS[str(layer["kind"])]
        for node in nodes:
            ax.add_patch(
                Circle(
                    node,
                    radius=node_radius,
                    facecolor=color,
                    edgecolor="#7A9B76" if layer["kind"] == "hidden" else "#5B6F87",
                    linewidth=0.8,
                    zorder=2,
                )
            )

        if has_omitted:
            upper_nodes = [node for node in nodes if node[1] > 0]
            lower_nodes = [node for node in nodes if node[1] < 0]
            ax.plot(
                [x, x],
                [
                    min(node[1] for node in upper_nodes),
                    max(node[1] for node in lower_nodes),
                ],
                color="#555555",
                linewidth=0.7,
                linestyle=(0, (1, 2)),
                zorder=1,
            )

        label = f"{layer['name']}\n{layer['details']}"
        ax.text(
            x,
            -3.55,
            label,
            ha="center",
            va="top",
            fontsize=8.5,
            fontweight="bold",
            color="#111827",
            linespacing=1.25,
            bbox={
                "boxstyle": "round,pad=0.55,rounding_size=0.12",
                "facecolor": "white",
                "edgecolor": "#333333",
                "linewidth": 0.65,
            },
            zorder=3,
        )

    center_x = (len(layers) - 1) * x_spacing / 2
    ax.text(
        center_x,
        3.85,
        "Smart Bike Demand System · DNN Architecture",
        ha="center",
        fontsize=14,
        fontweight="bold",
        color="#0F172A",
    )
    ax.text(
        center_x,
        3.48,
        "Inputs are normalized · vertical dotted lines indicate omitted neurons",
        ha="center",
        fontsize=8.5,
        color="#64748B",
    )
    ax.text(
        center_x,
        -4.72,
        "Representative connections shown; each Dense layer is fully connected.",
        ha="center",
        fontsize=8,
        color="#64748B",
    )

    fig.savefig(output_path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Generated {output_path}")


if __name__ == "__main__":
    main()
