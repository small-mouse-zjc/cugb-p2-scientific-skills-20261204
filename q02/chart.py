"""Render source-backed scientific charts with editable text and a mark ledger."""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import warnings
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle


COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#45705b", "#775822", "#5B50A0", "#8A4800")
MARKERS = ("o", "s", "^", "D", "v", "P", "X", "<")
LINES = ("-", "--", "-.", ":")
KINDS = {"line", "scatter", "bar", "heatmap", "box"}
QUALIFIERS = {"=", ">", "<", "≥", "≤", ">=", "<="}


def read_source(path, panel):
    """Preserve physical CSV line ranges or XLSX sheet rows."""
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        with path.open("rb") as stream:
            workbook = load_workbook(stream, read_only=True, data_only=True)
            try:
                if "sheet" not in panel:
                    raise ValueError("XLSX requires the explicit source sheet name")
                sheet = workbook[panel["sheet"]]
                rows = enumerate(sheet.values, start=1)
                _, headers = next(rows)
                data = [(str(row_num), row) for row_num, row in rows]
            finally:
                workbook.close()
    else:
        delimiter = panel.get("delimiter", "\t" if path.suffix.lower() == ".tsv" else ",")
        with path.open(encoding=panel.get("encoding", "utf-8-sig"), newline="") as stream:
            rows = csv.reader(stream, delimiter=delimiter)
            headers = next(rows)
            data = []
            for row in rows:
                data.append((str(rows.line_num - sum(str(cell).count("\n") for cell in row))
                             + ":" + str(rows.line_num), row))
    headers = [str(header).strip() if header is not None else "" for header in headers]
    named = [header for header in headers if header]
    if len(set(named)) != len(named):
        raise ValueError(f"{path.name}: duplicate column names")
    records = []
    for locator, row in data:
        if not any(cell not in ("", None) for cell in row):
            continue
        if len(row) != len(headers):
            raise ValueError(f"{path.name} row {locator}: {len(row)} cells for {len(headers)} headers")
        records.append((locator, dict(zip(headers, row))))
    return set(named), records


def number(raw, heading, locator):
    try:
        result = float(raw)
        if math.isfinite(result):
            return result
    except (ValueError, TypeError):
        pass
    raise ValueError(f"row {locator}, column {heading}: expected a finite numeric value, got {raw!r}")


def source_records(panel, base, ledger, section):
    path = (base / panel["source"]).resolve()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    headers, records = read_source(path, panel)
    kind = panel["kind"]
    if kind not in KINDS:
        raise ValueError(f"Unsupported chart type {kind!r}")
    fields = {"x": panel["x"]}
    if kind == "box":
        fields.update(panel["quantiles"])
        if set(panel["quantiles"]) != {"low", "q1", "median", "q3", "high"}:
            raise ValueError("box requires five published quantile/whisker columns")
    else:
        fields["y"] = panel["y"]
    for key in ("series", "z", "error", "error_low", "error_high", "n", "qualifier"):
        if key in panel:
            fields[key] = panel[key]
    criteria = panel.get("where", {})
    unknown = (set(fields.values()) | set(criteria)) - headers
    if unknown:
        raise ValueError(f"{path.name}: missing named columns {sorted(unknown)}")
    if ("error_low" in fields) != ("error_high" in fields) or (
        "error" in fields and "error_low" in fields
    ):
        raise ValueError("Choose either symmetric error or paired lower/upper error lengths")
    if ("error" in fields or "error_low" in fields) and not panel.get("error_label"):
        raise ValueError("The source meaning of the uncertainty bars is required")
    if kind in {"box", "heatmap"} and ("error" in fields or "error_low" in fields):
        raise ValueError(f"{kind} does not support overlaying error lengths")
    if "qualifier" in fields and kind not in {"bar", "scatter"}:
        raise ValueError("An inequality qualifier requires a bar or scatter panel")
    if kind == "heatmap" and ("z" not in fields or not panel.get("zlabel") or "series" in fields):
        raise ValueError("Heatmap requires z and zlabel, with no series")
    numeric = set(fields) - {"series", "x", "n", "qualifier"}
    if kind == "heatmap":
        numeric.remove("y")
    if kind in {"line", "scatter"} and panel.get("x_mode", "numeric") == "numeric":
        numeric.add("x")

    values = []
    missing = []
    for locator, columns in records:
        if any(str(columns[key]).strip() not in {str(value) for value in (
            allowed if isinstance(allowed, list) else [allowed]
        )} for key, allowed in criteria.items()):
            continue
        raw = {role: columns[column] for role, column in fields.items()}
        if any(raw[key] is None or str(raw[key]).strip() == "" for key in raw):
            if panel.get("missing", "error") != "report-and-skip":
                raise ValueError(f"{path.name} row {locator}: missing mapped value")
            missing.append(locator)
            # A missing line ordinate remains a visible discontinuity in plotted order.
            if kind == "line" and str(raw.get("x") or "").strip() and (
                "series" not in fields or str(raw.get("series") or "").strip()
            ):
                x = number(raw["x"], fields["x"], locator) if "x" in numeric else str(raw["x"]).strip()
                values.append({"x": x, "y": math.nan, "series": str(raw.get("series") or "").strip()})
            continue
        actual = {key: number(value, fields[key], locator) if key in numeric else str(value).strip()
                  for key, value in raw.items()}
        if actual.get("qualifier", "=") not in QUALIFIERS:
            raise ValueError(f"row {locator}: invalid equality or inequality operator")
        if actual.get("qualifier", "=") != "=" and ("error" in actual or "error_low" in actual):
            raise ValueError(f"row {locator}: a reported bound has no observed error length")
        for key in ("error", "error_low", "error_high"):
            if actual.get(key, 0) < 0:
                raise ValueError(f"row {locator}: {key} has negative magnitude")
        if kind == "box":
            ordered = [actual[key] for key in ("low", "q1", "median", "q3", "high")]
            if ordered != sorted(ordered):
                raise ValueError(f"row {locator}: quantiles and whiskers are out of order")
        mark = f"{section}-mark-{len(ledger) + 1}"
        ledger.append({"mark": mark, "file": panel["source"], "sha256": digest,
                       "sheet": panel.get("sheet"), "row": locator, "fields": fields, "source_values": raw})
        values.append(dict(actual, mark=mark))
    if not any("mark" in value for value in values):
        raise ValueError(f"{path.name}: no usable rows after filtering")
    return values, missing


def ordered_labels(config, observed, field):
    keys = list(dict.fromkeys(observed))
    explicit = config.get(field)
    if explicit is not None and (len(explicit) != len(keys) or set(explicit) != set(keys)):
        raise ValueError(f"{field} must list each plotted label exactly once")
    return keys if explicit is None else explicit


def draw_bound(ax, x, row, color, span):
    """Place an open or closed limit marker and point toward admissible values."""
    qualifier = row["qualifier"].replace(">=", "≥").replace("<=", "≤")
    value = row["y"]
    if ax.get_yscale() == "log":
        tip = value * (1.32 if qualifier in {">", "≥"} else 1 / 1.32)
    else:
        tip = value + (1 if qualifier in {">", "≥"} else -1) * span * .14
    marker = ax.scatter(x, value, s=31, facecolors="white" if qualifier in {">", "<"} else color,
                        edgecolors=color, linewidths=1.2, zorder=5)
    marker.set_gid(row["mark"])
    arrow = ax.annotate("", xy=(x, tip), xytext=(x, value), annotation_clip=False,
                        arrowprops={"color": color, "arrowstyle": "-|>", "lw": 1.05, "shrinkB": 0},
                        zorder=4)
    arrow.set_gid(row["mark"] + "-direction")
    label = ax.annotate(f"{qualifier}{value:g}", xy=(x, tip), xytext=(6, 0),
                        textcoords="offset points", va="center", color=color, fontsize="small")
    label.set_gid(row["mark"] + "-limit")
    ax.update_datalim([(x, tip)])
    ax.autoscale_view()


def render_panel(ax, panel, rows):
    kind = panel["kind"]
    groups = defaultdict(list)
    for row in rows:
        groups[row.get("series", "")].append(row)
    order = ordered_labels(panel, groups, "series_order")
    categorical = kind in {"bar", "box", "heatmap"} or panel.get("x_mode") == "category"
    if categorical:
        x_labels = ordered_labels(panel, (row["x"] for row in rows), "x_order")
        x_index = {label: index for index, label in enumerate(x_labels)}
        ax.set_xticks(range(len(x_labels)), x_labels)

    if kind == "heatmap":
        y_labels = ordered_labels(panel, (row["y"] for row in rows), "y_order")
        ax.set_yticks(range(len(y_labels)), y_labels)
        minima = min(row["z"] for row in rows)
        maxima = max(row["z"] for row in rows)
        low, high = panel.get("clim", [minima, maxima if maxima > minima else minima + 1])
        if not low < high or minima < low or maxima > high:
            raise ValueError("clim excludes source values or has zero range")
        scale = matplotlib.colors.Normalize(low, high)
        cmap = matplotlib.colormaps[panel.get("cmap", "cividis")]
        seen = set()
        for row in rows:
            x, y = x_index[row["x"]], y_labels.index(row["y"])
            if (x, y) in seen:
                raise ValueError("Heatmap has multiple source rows for one cell. Resolve explicitly.")
            seen.add((x, y))
            cell = Rectangle((x - 0.5, y - 0.5), 1, 1, color=cmap(scale(row["z"])), linewidth=0)
            cell.set_gid(row["mark"])
            ax.add_patch(cell)
        for x in range(len(x_labels)):
            for y in range(len(y_labels)):
                if (x, y) not in seen:
                    ax.add_patch(Rectangle((x - .5, y - .5), 1, 1, hatch="///", fill=False,
                                           edgecolor="#b9bfca", linewidth=.25))
        ax.set_xlim(-.5, len(x_labels) - .5)
        ax.set_ylim(len(y_labels) - .5, -.5)
        ax.figure.colorbar(matplotlib.cm.ScalarMappable(norm=scale, cmap=cmap), ax=ax,
                           label=panel["zlabel"], shrink=.88)
        return

    if len(order) > len(COLORS):
        raise ValueError("More than eight series in one panel. Split panels by a sourced grouping.")
    width = .76 / len(order)
    bound_data = [row["y"] for row in rows if "mark" in row and "qualifier" in row]
    bound_span = max(bound_data + [0]) - min(bound_data + [0]) or 1
    for index, name in enumerate(order):
        series = groups[name]
        color, marker = COLORS[index], MARKERS[index]
        plotting = [(x_index[row["x"]] if categorical else row["x"], row) for row in series]
        if kind == "line":
            if panel.get("sort_x", True):
                plotting.sort(key=lambda item: item[0])
            ax.plot([x for x, _ in plotting], [row["y"] for _, row in plotting],
                    color=color, linestyle=LINES[index % len(LINES)], linewidth=1.35, zorder=2)
        seen = set()
        for x, row in plotting:
            if "mark" not in row:
                continue
            if kind in {"bar", "box"}:
                if x in seen:
                    raise ValueError(f"More than one {kind} entry for series {name!r} at {row['x']!r}")
                seen.add(x)
                x += (index - (len(order) - 1) / 2) * width
            label = name if len(seen) == 1 and kind in {"bar", "box"} else "_nolegend_"
            if row.get("qualifier", "=") != "=":
                draw_bound(ax, x, row, color, bound_span)
                if label != "_nolegend_" and name:
                    ax.plot([], [], marker="o", color=color, linestyle="", label=name)
            elif kind == "bar":
                patch = ax.bar(x, row["y"], width * .9, color=color, edgecolor="#263241", linewidth=.45,
                               hatch=("", "//", "..", "xx")[index % 4], label=label)[0]
                patch.set_gid(row["mark"])
            elif kind == "box":
                patch = ax.bxp([{"med": row["median"], "q1": row["q1"], "q3": row["q3"],
                                 "whislo": row["low"], "whishi": row["high"], "fliers": []}],
                               positions=[x], widths=width * .8, patch_artist=True, showfliers=False,
                               manage_ticks=False, boxprops={"facecolor": color, "alpha": .64},
                               medianprops={"color": "#151d28", "linewidth": 1.3})["boxes"][0]
                patch.set_gid(row["mark"])
                patch.set_label(label)
            else:
                ax.scatter(x, row["y"], s=28, color=color, marker=marker, linewidths=.45,
                           edgecolors="#182231", zorder=3).set_gid(row["mark"])
            if "error" in row or "error_low" in row:
                low, high = (row["error"], row["error"]) if "error" in row else (row["error_low"], row["error_high"])
                ax.errorbar(x, row["y"], yerr=[[low], [high]], fmt="none", ecolor="#333d4d", capsize=2.4,
                            elinewidth=.8, zorder=4).lines[2][0].set_gid(row["mark"] + "-uncertainty")
        if name and kind in {"line", "scatter"}:
            ax.plot([], [], marker=marker, color=color, linestyle=LINES[index % len(LINES)] if kind == "line" else "",
                    label=name)
    if any(order):
        ax.legend(loc="best", frameon=True, framealpha=.94, fontsize="small", ncols=2 if len(order) > 4 else 1)


def plot(spec, base, stage):
    panels = spec["panels"]
    if not 1 <= len(panels) <= 12:
        raise ValueError("Provide between one and twelve panels")
    formats = tuple(dict.fromkeys(["svg", *spec.get("formats", ["png", "pdf"])]))
    if set(formats) - {"svg", "png", "pdf", "tiff", "eps"}:
        raise ValueError("Allowed formats are svg, png, pdf, tiff and eps")
    columns = int(spec.get("columns", min(len(panels), 2)))
    if not 1 <= columns <= len(panels):
        raise ValueError("columns must be between one and number of panels")
    row_count = math.ceil(len(panels) / columns)
    size = spec.get("size_mm", [94 * columns, 67 * row_count])
    dpi = int(spec.get("dpi", 300))
    if len(size) != 2 or min(size) < 30 or max(size) > 550 or not 72 <= dpi <= 1200:
        raise ValueError("Use a 30–550 mm canvas and a DPI between 72 and 1200")
    requested_font = spec.get("font")
    if requested_font:
        font_manager.findfont(requested_font, fallback_to_default=False)
    matplotlib.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "source-chart-v1",
                               "pdf.fonttype": 42, "ps.fonttype": 42, "font.size": spec.get("font_pt", 8.5),
                               "font.family": [requested_font] if requested_font else ["DejaVu Sans"],
                               "axes.spines.top": False, "axes.spines.right": False, "axes.labelpad": 4,
                               "axes.labelcolor": "#263241", "text.color": "#202b39"})
    fig, axes = plt.subplots(row_count, columns, squeeze=False, layout="constrained",
                             figsize=[dimension / 25.4 for dimension in size])
    ledger, omitted, exported = [], [], []
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        for i, panel in enumerate(panels):
            if not panel.get("xlabel") or not panel.get("ylabel"):
                raise ValueError(f"panel {i + 1} is missing source-verified axis labels")
            ax = axes.flat[i]
            section = f"panel-{i + 1}"
            ax.set_gid(section)
            rows, missing = source_records(panel, base, ledger, section)
            omitted.extend({"panel": section, "row": row} for row in missing)
            xscale, yscale = panel.get("xscale", "linear"), panel.get("yscale", "linear")
            if xscale not in {"linear", "log"} or yscale not in {"linear", "log"}:
                raise ValueError("Scales must be linear or log")
            if xscale == "log" and (panel["kind"] not in {"line", "scatter"} or any(
                not isinstance(row["x"], float) or row["x"] <= 0 for row in rows
            )):
                raise ValueError("A logarithmic x axis requires positive numeric source x values")
            if yscale == "log" and (panel["kind"] not in {"line", "scatter"} or any(
                row["y"] - row.get("error_low", row.get("error", 0)) <= 0 for row in rows
            )):
                raise ValueError("A logarithmic y axis requires positive numeric values and error limits")
            ax.set_xscale(xscale)
            ax.set_yscale(yscale)
            render_panel(ax, panel, rows)
            if panel["kind"] != "heatmap":
                ax.grid(axis="y", linewidth=.35, color="#dce1e9", zorder=0)
                ax.set_axisbelow(True)
            ax.set_xlabel(panel["xlabel"])
            ax.set_ylabel(panel["ylabel"])
            title = "  ".join(part for part in ((chr(65+i) if len(panels) > 1 else ""), panel.get("title", "")) if part)
            ax.set_title(title, loc="left", fontsize="medium", fontweight="bold")
            if panel.get("error_label"):
                ax.set_title(panel["error_label"], loc="right", fontsize="small")
            if panel["kind"] in {"bar", "box", "heatmap"} or panel.get("x_mode") == "category":
                labels = ax.get_xticklabels()
                if sum(max(1, len(label.get_text())) for label in labels) > 25:
                    plt.setp(labels, rotation=30, ha="right", rotation_mode="anchor")
        for ax in list(axes.flat)[len(panels):]:
            ax.set_visible(False)
        if spec.get("title"):
            fig.suptitle(spec["title"], fontweight="bold", x=.02, ha="left")
        for extension in formats:
            options = {"svg": {"metadata": {"Date": None}},
                       "pdf": {"metadata": {"CreationDate": None, "ModDate": None}},
                       "tiff": {"pil_kwargs": {"compression": "tiff_lzw"}}}.get(extension, {})
            filename = "chart." + extension
            fig.savefig(stage / filename, dpi=dpi, transparent=spec.get("transparent", False), **options)
            exported.append(filename)
        messages = sorted({str(warning.message) for warning in captured
                           if re.search("Glyph|layout", str(warning.message), re.I)})
    plt.close(fig)
    svg = (stage / "chart.svg").read_text(encoding="utf-8")
    if "<text" not in svg or any(f'id="{item["mark"]}"' not in svg for item in ledger):
        raise ValueError("Editable text or a mapped SVG mark did not survive export")
    return {"case_id": spec.get("case_id"), "main_result": "chart.svg",
            "status": "partial" if messages or omitted else "completed",
            "sources": sorted({item["file"] for item in ledger}), "exports": exported,
            "size_mm": size, "dpi": dpi, "color_model": "RGB", "font": matplotlib.rcParams["font.family"],
            "changes": spec.get("changes", []), "uncertainty": messages,
            "omitted_rows": omitted, "evidence": ledger}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output) as staging:
        stage = Path(staging)
        config = json.loads(args.spec.read_text(encoding="utf-8-sig"))
        result = plot(config, args.spec.resolve().parent, stage)
        (stage / "chart-spec.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        (stage / "chart-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        for artifact in stage.iterdir():
            os.replace(artifact, args.output / artifact.name)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, StopIteration, ImportError) as error:
        sys.exit(str(error) or type(error).__name__)
