import csv
import math
import os
import platform
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "csv"
CHART_DIR = ROOT / "charts"
STUDENT_ID = "student-id"
STUDENT_NAME = "student-name"
BASE_NAME = f"{STUDENT_ID}-{STUDENT_NAME}"
REPORT_PATH = ROOT / f"{BASE_NAME}-实验报告.docx"
SUMMARY_REC_PATH = CSV_DIR / "recursion_summary.csv"
DIST_REC_PATH = CSV_DIR / "recursion_size_distribution_n1000.csv"

SEED = "20260609"
OS_TEXT = "Microsoft Windows NT 10.0.26100.0"
CPU_TEXT = os.environ.get("PROCESSOR_IDENTIFIER", "Intel64 Family 6 Model 183 Stepping 1, GenuineIntel")
LOGICAL_PROCESSORS = os.environ.get("NUMBER_OF_PROCESSORS", "24")
RAM_TEXT = "15.71 GB"
COMPILER_TEXT = "gcc.exe (MinGW-W64) 8.1.0"
PYTHON_TEXT = platform.python_version()


def read_csv_dict(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def to_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default


def to_int(value, default=0):
    try:
        return int(float(value))
    except Exception:
        return default


def font(size, bold=False):
    candidates = []
    if bold:
        candidates.extend([
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
            r"C:\Windows\Fonts\msyhbd.ttc",
        ])
    candidates.extend([
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\times.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simsun.ttc",
    ])
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


FONT_TITLE = font(28, True)
FONT_AXIS = font(18, False)
FONT_SMALL = font(15, False)
FONT_LEGEND = font(16, False)
FONT_BOLD = font(16, True)

PALETTE = ["#1F77B4", "#D62728", "#2CA02C", "#9467BD", "#FF7F0E", "#17BECF", "#8C564B", "#7F7F7F"]


def draw_text_center(draw, xy, text, fnt, fill="#111111"):
    bbox = draw.textbbox((0, 0), text, font=fnt)
    x = xy[0] - (bbox[2] - bbox[0]) / 2
    y = xy[1] - (bbox[3] - bbox[1]) / 2
    draw.text((x, y), text, font=fnt, fill=fill)


def nice_log_ticks(min_v, max_v):
    if min_v <= 0:
        min_v = 1e-3
    lo = math.floor(math.log10(min_v))
    hi = math.ceil(math.log10(max_v))
    ticks = []
    for e in range(lo, hi + 1):
        ticks.append(10 ** e)
    return ticks


def fmt_tick(v):
    if v >= 1_000_000_000:
        return f"{v/1_000_000_000:.0f}B"
    if v >= 1_000_000:
        return f"{v/1_000_000:.0f}M"
    if v >= 1_000:
        return f"{v/1_000:.0f}K"
    if v >= 1:
        return f"{v:.0f}"
    if v >= 0.1:
        return f"{v:.1f}"
    if v >= 0.01:
        return f"{v:.2f}"
    return f"{v:.3f}"


def line_chart_numeric(series, out_path, title, x_label, y_label, log_x=False, log_y=False):
    width, height = 1280, 760
    left, right, top, bottom = 105, 250, 80, 105
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    all_x = [x for s in series for x, y in s["points"] if y is not None and y > 0]
    all_y = [y for s in series for x, y in s["points"] if y is not None and y > 0]
    if not all_x or not all_y:
        img.save(out_path)
        return

    def tx(x):
        return math.log10(x) if log_x else x

    def ty(y):
        return math.log10(y) if log_y else y

    x_min, x_max = min(tx(x) for x in all_x), max(tx(x) for x in all_x)
    y_min, y_max = min(ty(y) for y in all_y), max(ty(y) for y in all_y)
    if y_min == y_max:
        y_min *= 0.9
        y_max *= 1.1
    y_pad = (y_max - y_min) * 0.08
    y_min -= y_pad
    y_max += y_pad

    plot_w = width - left - right
    plot_h = height - top - bottom

    def px(x):
        if x_max == x_min:
            return left + plot_w / 2
        return left + (tx(x) - x_min) / (x_max - x_min) * plot_w

    def py(y):
        return top + (y_max - ty(y)) / (y_max - y_min) * plot_h

    draw.rectangle([left, top, width - right, height - bottom], outline="#222222", width=2)
    draw_text_center(draw, (width / 2, 35), title, FONT_TITLE)

    if log_y:
        ticks = nice_log_ticks(min(all_y), max(all_y))
    else:
        ticks = [min(all_y) + (max(all_y) - min(all_y)) * i / 5 for i in range(6)]
    for t in ticks:
        if t <= 0:
            continue
        y = py(t)
        if top <= y <= height - bottom:
            draw.line([left, y, width - right, y], fill="#E5E7EB", width=1)
            draw.text((8, y - 10), fmt_tick(t), font=FONT_SMALL, fill="#374151")

    x_ticks = sorted(set(all_x))
    for x in x_ticks:
        xx = px(x)
        draw.line([xx, height - bottom, xx, height - bottom + 6], fill="#222222", width=1)
        draw_text_center(draw, (xx, height - bottom + 26), fmt_tick(x), FONT_SMALL, fill="#374151")

    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        pts = [(px(x), py(y)) for x, y in s["points"] if y is not None and y > 0]
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=4)
        for x, y in pts:
            draw.ellipse([x - 5, y - 5, x + 5, y + 5], fill=color, outline="white", width=2)

    legend_x = width - right + 25
    legend_y = top + 10
    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        y = legend_y + idx * 28
        draw.line([legend_x, y + 8, legend_x + 30, y + 8], fill=color, width=4)
        draw.text((legend_x + 40, y), s["label"], font=FONT_LEGEND, fill="#111827")

    draw_text_center(draw, ((left + width - right) / 2, height - 35), x_label, FONT_AXIS)
    draw.text((18, top - 45), y_label, font=FONT_AXIS, fill="#111827")
    img.save(out_path)


def line_chart_category(series, categories, out_path, title, y_label, log_y=True):
    width, height = 1380, 780
    left, right, top, bottom = 110, 300, 80, 125
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    all_y = [y for s in series for y in s["values"] if y is not None and y > 0]
    if not all_y:
        img.save(out_path)
        return
    y_min_raw, y_max_raw = min(all_y), max(all_y)

    def ty(y):
        return math.log10(y) if log_y else y

    y_min, y_max = ty(y_min_raw), ty(y_max_raw)
    y_pad = max((y_max - y_min) * 0.08, 0.1)
    y_min -= y_pad
    y_max += y_pad
    plot_w = width - left - right
    plot_h = height - top - bottom

    def px(i):
        if len(categories) == 1:
            return left + plot_w / 2
        return left + i / (len(categories) - 1) * plot_w

    def py(y):
        return top + (y_max - ty(y)) / (y_max - y_min) * plot_h

    draw.rectangle([left, top, width - right, height - bottom], outline="#222222", width=2)
    draw_text_center(draw, (width / 2, 35), title, FONT_TITLE)

    ticks = nice_log_ticks(y_min_raw, y_max_raw) if log_y else [y_min_raw + (y_max_raw - y_min_raw) * i / 5 for i in range(6)]
    for t in ticks:
        if t <= 0:
            continue
        y = py(t)
        if top <= y <= height - bottom:
            draw.line([left, y, width - right, y], fill="#E5E7EB", width=1)
            draw.text((10, y - 10), fmt_tick(t), font=FONT_SMALL, fill="#374151")

    for i, lab in enumerate(categories):
        xx = px(i)
        draw.line([xx, height - bottom, xx, height - bottom + 6], fill="#222222", width=1)
        draw_text_center(draw, (xx, height - bottom + 24), str(i + 1), FONT_SMALL, fill="#374151")
        draw_text_center(draw, (xx, height - bottom + 48), lab, FONT_SMALL, fill="#4B5563")

    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        segment = []
        all_pts = []
        for i, y in enumerate(s["values"]):
            if y is not None and y > 0:
                pt = (px(i), py(y))
                segment.append(pt)
                all_pts.append(pt)
            else:
                if len(segment) >= 2:
                    draw.line(segment, fill=color, width=3)
                segment = []
        if len(segment) >= 2:
            draw.line(segment, fill=color, width=3)
        for x, y in all_pts:
            draw.ellipse([x - 4, y - 4, x + 4, y + 4], fill=color, outline="white", width=1)

    legend_x = width - right + 25
    legend_y = top + 10
    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        y = legend_y + idx * 26
        draw.line([legend_x, y + 8, legend_x + 28, y + 8], fill=color, width=3)
        draw.text((legend_x + 36, y), s["label"], font=FONT_LEGEND, fill="#111827")

    draw_text_center(draw, ((left + width - right) / 2, height - 28), "case index / item count", FONT_AXIS)
    draw.text((18, top - 45), y_label, font=FONT_AXIS, fill="#111827")
    img.save(out_path)


def bar_chart_grouped(labels, series, out_path, title, y_label, log_y=True):
    width, height = 1280, 760
    left, right, top, bottom = 105, 230, 80, 130
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    all_y = [v for s in series for v in s["values"] if v > 0]
    y_min_raw, y_max_raw = max(min(all_y), 1), max(all_y)

    def ty(y):
        return math.log10(y) if log_y else y

    y_min, y_max = ty(y_min_raw), ty(y_max_raw)
    y_min -= 0.1
    y_max += max((y_max - y_min) * 0.08, 0.1)
    plot_w = width - left - right
    plot_h = height - top - bottom

    def py(y):
        return top + (y_max - ty(max(y, 1))) / (y_max - y_min) * plot_h

    draw.rectangle([left, top, width - right, height - bottom], outline="#222222", width=2)
    draw_text_center(draw, (width / 2, 35), title, FONT_TITLE)

    for t in nice_log_ticks(y_min_raw, y_max_raw):
        y = py(t)
        if top <= y <= height - bottom:
            draw.line([left, y, width - right, y], fill="#E5E7EB", width=1)
            draw.text((10, y - 10), fmt_tick(t), font=FONT_SMALL, fill="#374151")

    group_w = plot_w / len(labels)
    bar_w = min(28, group_w / (len(series) + 1))
    for i, lab in enumerate(labels):
        center = left + group_w * (i + 0.5)
        draw_text_center(draw, (center, height - bottom + 28), lab, FONT_SMALL, fill="#374151")
        for j, s in enumerate(series):
            v = s["values"][i]
            x0 = center - (len(series) * bar_w) / 2 + j * bar_w
            x1 = x0 + bar_w * 0.82
            y0 = py(v)
            draw.rectangle([x0, y0, x1, height - bottom], fill=s.get("color", PALETTE[j]), outline=None)

    legend_x = width - right + 25
    for j, s in enumerate(series):
        y = top + 12 + j * 28
        color = s.get("color", PALETTE[j])
        draw.rectangle([legend_x, y, legend_x + 24, y + 14], fill=color)
        draw.text((legend_x + 34, y - 2), s["label"], font=FONT_LEGEND, fill="#111827")

    draw.text((18, top - 45), y_label, font=FONT_AXIS, fill="#111827")
    img.save(out_path)


def generate_recursion_summaries():
    summary_rows = []
    dist_counts = defaultdict(lambda: defaultdict(int))

    for algorithm, filename in [("Merge Sort", "merge_recursion_sizes.csv"), ("Quick Sort", "quick_recursion_sizes.csv")]:
        by_n = defaultdict(list)
        with open(CSV_DIR / filename, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                n = to_int(row["n"])
                size = to_int(row["subproblem_size"])
                by_n[n].append(size)
                if n == 1000:
                    if size <= 1:
                        bucket = "1"
                    else:
                        lo = 2 ** int(math.floor(math.log2(size)))
                        hi = 2 ** int(math.ceil(math.log2(size)))
                        if lo == hi:
                            bucket = str(size)
                        else:
                            bucket = f"{lo+1}-{hi}"
                    dist_counts[bucket][algorithm] += 1
        for n, sizes in sorted(by_n.items()):
            summary_rows.append({
                "algorithm": algorithm,
                "n": n,
                "recursive_call_count": len(sizes),
                "max_size": max(sizes),
                "min_size": min(sizes),
                "mean_size": f"{sum(sizes)/len(sizes):.2f}",
                "unit_size_calls": sum(1 for s in sizes if s == 1),
            })

    write_csv(
        SUMMARY_REC_PATH,
        summary_rows,
        ["algorithm", "n", "recursive_call_count", "max_size", "min_size", "mean_size", "unit_size_calls"],
    )

    order = ["1", "2", "3-4", "5-8", "9-16", "17-32", "33-64", "65-128", "129-256", "257-512", "513-1024"]
    dist_rows = []
    for bucket in order:
        dist_rows.append({
            "bucket": bucket,
            "merge_sort_calls": dist_counts[bucket]["Merge Sort"],
            "quick_sort_calls": dist_counts[bucket]["Quick Sort"],
        })
    write_csv(DIST_REC_PATH, dist_rows, ["bucket", "merge_sort_calls", "quick_sort_calls"])
    return summary_rows, dist_rows


def generate_charts():
    CHART_DIR.mkdir(exist_ok=True)
    sorting = read_csv_dict(CSV_DIR / "sorting_counts.csv")
    n_values = [to_int(r["n"]) for r in sorting]
    line_chart_numeric(
        [
            {"label": "Bubble Sort", "points": [(to_int(r["n"]), to_float(r["bubble_comparisons"])) for r in sorting], "color": "#D62728"},
            {"label": "Merge Sort", "points": [(to_int(r["n"]), to_float(r["merge_comparisons"])) for r in sorting], "color": "#1F77B4"},
            {"label": "Quick Sort", "points": [(to_int(r["n"]), to_float(r["quick_comparisons"])) for r in sorting], "color": "#2CA02C"},
        ],
        CHART_DIR / "sorting_comparison_counts.png",
        "Sorting Comparison Counts",
        "input size n (log scale)",
        "comparisons (log scale)",
        log_x=True,
        log_y=True,
    )

    summary_rows, dist_rows = generate_recursion_summaries()
    by_algo = defaultdict(list)
    for row in summary_rows:
        by_algo[row["algorithm"]].append((to_int(row["n"]), to_float(row["recursive_call_count"])))
    line_chart_numeric(
        [
            {"label": "Merge Sort calls", "points": by_algo["Merge Sort"], "color": "#1F77B4"},
            {"label": "Quick Sort calls", "points": by_algo["Quick Sort"], "color": "#2CA02C"},
        ],
        CHART_DIR / "recursion_call_counts.png",
        "Recursive Call Counts",
        "input size n (log scale)",
        "recursive calls (log scale)",
        log_x=True,
        log_y=True,
    )

    labels = [r["bucket"] for r in dist_rows]
    bar_chart_grouped(
        labels,
        [
            {"label": "Merge Sort", "values": [to_float(r["merge_sort_calls"]) for r in dist_rows], "color": "#1F77B4"},
            {"label": "Quick Sort", "values": [to_float(r["quick_sort_calls"]) for r in dist_rows], "color": "#2CA02C"},
        ],
        CHART_DIR / "recursion_size_distribution_n1000.png",
        "Subproblem Size Distribution (n=1000)",
        "calls (log scale)",
        log_y=True,
    )

    small = read_csv_dict(CSV_DIR / "small_knapsack_results.csv")
    small_cases = sorted({(to_int(r["case_index"]), to_int(r["n"])) for r in small})
    small_categories = [str(n) for _, n in small_cases]
    small_colors = {
        "bruteforce": "#D62728",
        "dynamic_programming": "#1F77B4",
        "greedy": "#2CA02C",
        "backtracking": "#9467BD",
    }
    small_labels = {
        "bruteforce": "Brute force",
        "dynamic_programming": "DP",
        "greedy": "Greedy",
        "backtracking": "Backtracking",
    }
    small_series = []
    for alg in ["bruteforce", "dynamic_programming", "greedy", "backtracking"]:
        values = []
        for ci, _n in small_cases:
            match = next((r for r in small if to_int(r["case_index"]) == ci and r["algorithm"] == alg), None)
            if match and match["status"] == "executed":
                values.append(max(to_float(match["execution_time_ms"]), 0.001))
            else:
                values.append(None)
        small_series.append({"label": small_labels[alg], "values": values, "color": small_colors[alg]})

    line_chart_category(
        small_series,
        small_categories,
        CHART_DIR / "knapsack_runtime_small_scale.png",
        "Small-scale 0-1 Knapsack Runtime",
        "time in ms (log scale)",
        log_y=True,
    )

    kres = read_csv_dict(CSV_DIR / "knapsack_results.csv")
    cases = []
    seen = set()
    for r in kres:
        ci = to_int(r["case_index"])
        n = to_int(r["n"])
        if ci > 0 and ci not in seen:
            seen.add(ci)
            cases.append((ci, n))
    categories = [f"{n//1000}k" if n >= 1000 else str(n) for _, n in sorted(cases)]
    capacities = [10000, 100000, 1000000]

    runtime_series = []
    memory_series = []
    colors = {
        ("dynamic_programming", 10000): "#1F77B4",
        ("dynamic_programming", 100000): "#9467BD",
        ("dynamic_programming", 1000000): "#17BECF",
        ("greedy", 10000): "#2CA02C",
        ("greedy", 100000): "#FF7F0E",
        ("greedy", 1000000): "#D62728",
    }
    for alg in ["dynamic_programming", "greedy"]:
        for cap in capacities:
            values = []
            mems = []
            for ci, _n in sorted(cases):
                match = next((r for r in kres if to_int(r["case_index"]) == ci and to_int(r["capacity"]) == cap and r["algorithm"] == alg), None)
                if match and match["status"] == "executed":
                    values.append(max(to_float(match["execution_time_ms"]), 0.001))
                    mems.append(max(to_float(match["estimated_memory_bytes"]) / (1024 * 1024), 0.001))
                else:
                    values.append(None)
                    if match:
                        mems.append(max(to_float(match["estimated_memory_bytes"]) / (1024 * 1024), 0.001))
                    else:
                        mems.append(None)
            label_alg = "DP" if alg == "dynamic_programming" else "Greedy"
            runtime_series.append({"label": f"{label_alg} C={cap}", "values": values, "color": colors[(alg, cap)]})
            memory_series.append({"label": f"{label_alg} C={cap}", "values": mems, "color": colors[(alg, cap)]})

    line_chart_category(
        runtime_series,
        categories,
        CHART_DIR / "knapsack_runtime_large_scale.png",
        "Large-scale 0-1 Knapsack Runtime",
        "time in ms (log scale)",
        log_y=True,
    )
    line_chart_category(
        memory_series,
        categories,
        CHART_DIR / "knapsack_memory_comparison.png",
        "0-1 Knapsack Estimated Memory",
        "memory in MB (log scale)",
        log_y=True,
    )


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_text(cell, text, bold=False, size=9.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(str(text))
    apply_run_font(run, size=size, bold=bold)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def apply_run_font(run, size=12, bold=False, color=None, east_asia="宋体", latin="Times New Roman"):
    run.font.name = latin
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def setup_doc_styles(doc):
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    for style_name in ["Normal", "Body Text"]:
        style = styles[style_name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        style.font.size = Pt(12)
        style.paragraph_format.line_spacing = 1.25
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.space_before = Pt(0)

    heading_specs = {
        "Heading 1": (16, "2E74B5", 14, 7),
        "Heading 2": (13, "2E74B5", 10, 5),
        "Heading 3": (12, "1F4D78", 6, 3),
    }
    for name, (size, color, before, after) in heading_specs.items():
        style = styles[name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.line_spacing = 1.25

    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number(p)


def add_page_number(paragraph):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)
    apply_run_font(run, size=10.5)


def add_para(doc, text="", style=None, align=None, bold=False, size=12, color=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    run = p.add_run(text)
    apply_run_font(run, size=size, bold=bold, color=color)
    return p


def add_caption(doc, text, figure=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    apply_run_font(run, size=10.5, bold=False)
    p.paragraph_format.space_before = Pt(3 if figure else 0)
    p.paragraph_format.space_after = Pt(8 if figure else 3)


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        apply_run_font(run, size={1: 16, 2: 13, 3: 12}.get(level, 12), bold=True,
                       color="2E74B5" if level < 3 else "1F4D78")
    return p


def add_table(doc, caption, headers, rows, font_size=9.5):
    add_caption(doc, caption, figure=False)
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        set_cell_text(hdr[i], h, bold=True, size=font_size)
        set_cell_shading(hdr[i], "F2F4F7")
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            set_cell_text(cells[i], value, bold=False, size=font_size)
    for row in table.rows:
        for cell in row.cells:
            cell.margin_top = Pt(2)
            cell.margin_bottom = Pt(2)
    doc.add_paragraph()
    return table


def add_bullets(doc, items):
    for text in items:
        p = doc.add_paragraph(style="List Bullet")
        run = p.add_run(text)
        apply_run_font(run)


def add_numbered(doc, items):
    for text in items:
        p = doc.add_paragraph(style="List Number")
        run = p.add_run(text)
        apply_run_font(run)


def add_code_block(doc, text):
    for line in text.strip().splitlines():
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(line)
        apply_run_font(run, size=9.5, latin="Courier New", east_asia="宋体")


def insert_image(doc, path, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Inches(6.2))
    add_caption(doc, caption, figure=True)


def summarize_1000_items():
    rows = read_csv_dict(CSV_DIR / "items" / "knapsack_items_1000.csv")
    weights = [to_int(r["weight"]) for r in rows]
    values = [to_float(r["value"]) for r in rows]
    return {
        "count": len(rows),
        "weight_min": min(weights),
        "weight_max": max(weights),
        "weight_avg": sum(weights) / len(weights),
        "value_min": min(values),
        "value_max": max(values),
        "value_avg": sum(values) / len(values),
        "sample_rows": rows[:20],
    }


def compact_knapsack_table(capacity_filter=None):
    rows = read_csv_dict(CSV_DIR / "knapsack_results.csv")
    cases = sorted({(to_int(r["case_index"]), to_int(r["n"]), to_int(r["capacity"])) for r in rows if to_int(r["case_index"]) > 0})
    out = []
    for ci, n, cap in cases:
        if capacity_filter is not None and cap != capacity_filter:
            continue
        dp = next(r for r in rows if to_int(r["case_index"]) == ci and to_int(r["capacity"]) == cap and r["algorithm"] == "dynamic_programming")
        gr = next(r for r in rows if to_int(r["case_index"]) == ci and to_int(r["capacity"]) == cap and r["algorithm"] == "greedy")
        dp_status = "执行" if dp["status"] == "executed" else "跳过"
        dp_time = f'{to_float(dp["execution_time_ms"]):.3f}' if dp["status"] == "executed" else "-"
        dp_value = f'{to_float(dp["total_value"]):.2f}' if dp["status"] == "executed" else "-"
        out.append([
            ci,
            n,
            dp_status,
            dp_time,
            dp_value,
            f'{to_float(gr["execution_time_ms"]):.3f}',
            f'{to_float(gr["total_value"]):.2f}',
        ])
    return out


def small_knapsack_table():
    rows = read_csv_dict(CSV_DIR / "small_knapsack_results.csv")
    out = []
    for r in rows:
        out.append([
            r["n"],
            r["capacity"],
            {
                "bruteforce": "蛮力法",
                "dynamic_programming": "动态规划",
                "greedy": "贪心法",
                "backtracking": "回溯法",
            }.get(r["algorithm"], r["algorithm"]),
            r["status"],
            r["selected_ids"],
            r["total_weight"],
            r["total_value"],
            f'{to_float(r["execution_time_ms"]):.3f}',
            r["estimated_memory_bytes"],
        ])
    return out


def execution_status_summary():
    rows = []
    large = read_csv_dict(CSV_DIR / "knapsack_results.csv")
    small = read_csv_dict(CSV_DIR / "small_knapsack_results.csv")
    algorithms = ["bruteforce", "dynamic_programming", "greedy", "backtracking"]
    names = {
        "bruteforce": "蛮力法",
        "dynamic_programming": "动态规划",
        "greedy": "贪心法",
        "backtracking": "回溯法",
    }
    for alg in algorithms:
        val_count = sum(1 for r in large if r["algorithm"] == alg and r["status"] == "validation_executed")
        small_count = sum(1 for r in small if r["algorithm"] == alg and r["status"] == "executed")
        large_exec = sum(1 for r in large if r["algorithm"] == alg and r["status"] == "executed")
        large_skip = sum(1 for r in large if r["algorithm"] == alg and r["status"] == "not_executed")
        if alg in ["bruteforce", "backtracking"]:
            rule = "大规模跳过：2^n 解空间不可承受"
        elif alg == "dynamic_programming":
            rule = "超过 n*C 转移或重构位集内存阈值时跳过"
        else:
            rule = "大规模全部执行；启发式可行解"
        rows.append([names[alg], val_count, small_count, large_exec, large_skip, rule])
    write_csv(
        CSV_DIR / "knapsack_execution_summary.csv",
        [
            {
                "algorithm": r[0],
                "validation_executed": r[1],
                "small_executed": r[2],
                "large_executed": r[3],
                "large_not_executed": r[4],
                "rule": r[5],
            }
            for r in rows
        ],
        ["algorithm", "validation_executed", "small_executed", "large_executed", "large_not_executed", "rule"],
    )
    return rows


def generate_report():
    sorting = read_csv_dict(CSV_DIR / "sorting_counts.csv")
    n100 = read_csv_dict(CSV_DIR / "sorting_n100_trials.csv")
    validation = read_csv_dict(CSV_DIR / "knapsack_validation.csv")
    rec_summary = read_csv_dict(SUMMARY_REC_PATH)
    items_stats = summarize_1000_items()
    status_summary = execution_status_summary()

    doc = Document()
    setup_doc_styles(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("算法设计与分析实验报告")
    apply_run_font(run, size=22, bold=True, color="0B2545")
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("排序算法与 0-1 背包问题实验")
    apply_run_font(run, size=14, bold=False, color="1F4D78")
    add_para(doc, f"学号：{STUDENT_ID}    姓名：{STUDENT_NAME}", align=WD_ALIGN_PARAGRAPH.CENTER, size=12)
    add_para(doc, "项目地址：https://github.com/your-username/algorithm-analysis-lab", align=WD_ALIGN_PARAGRAPH.CENTER, size=10.5)
    add_para(doc, "说明：本报告中的未执行项均按实验设计如实记录，不填充虚假运行时间。", align=WD_ALIGN_PARAGRAPH.CENTER, size=10.5, color="7A5A00")

    add_heading(doc, "一、实验设置", 1)
    add_heading(doc, "1. 实验目的", 2)
    add_para(doc, "本实验通过 C 语言实现排序问题和 0-1 背包问题的经典算法，并记录比较次数、递归子问题规模、运行时间和估计内存占用。实验目标是把实际增长趋势与时间复杂度理论结论进行对照，理解蛮力法、分治法、动态规划法、贪心法和回溯法在不同输入规模下的适用边界。")
    add_heading(doc, "2. 实验环境", 2)
    add_table(doc, "表1 实验环境", ["项目", "内容"], [
        ["学生", f"{STUDENT_ID} {STUDENT_NAME}"],
        ["操作系统", OS_TEXT],
        ["CPU", CPU_TEXT],
        ["逻辑处理器", LOGICAL_PROCESSORS],
        ["主存", RAM_TEXT],
        ["编译器", COMPILER_TEXT],
        ["程序设计语言", "C11"],
        ["随机种子", SEED],
        ["计时方法", "Windows QueryPerformanceCounter，高分辨率单调计时，单位 ms"],
    ], font_size=10.5)

    add_heading(doc, "二、实验原理", 1)
    add_table(doc, "表2 算法思想与复杂度概览", ["算法", "核心思想", "时间复杂度", "空间复杂度"], [
        ["冒泡排序", "相邻元素两两比较，逆序则交换，每一轮把当前最大元素放到末端。", "O(n^2)", "O(1)"],
        ["合并排序", "递归二分数组，分别排序后在线性时间内合并两个有序子数组。", "O(n log n)", "O(n)"],
        ["快速排序", "选取枢轴划分，小于等于枢轴和大于枢轴的元素分治排序。", "平均 O(n log n)，最坏 O(n^2)", "平均 O(log n) 递归栈"],
        ["蛮力背包", "枚举所有 2^n 个物品子集，选择满足容量约束且价值最大的子集。", "O(2^n n)", "O(n)"],
        ["动态规划背包", "dp[c] 表示容量 c 的最大价值，按物品逐个更新一维状态。", "O(nC)", "只求最优值为 O(C)；若完整记录选择路径可达 O(nC)"],
        ["贪心背包", "按价值密度 v/w 降序尝试放入物品，得到启发式可行解。", "O(n log n)", "O(n)"],
        ["回溯背包", "深度优先搜索解空间树，并用剩余价值上界剪枝。", "最坏 O(2^n)", "O(n)"],
    ], font_size=8.8)
    add_heading(doc, "伪码摘要", 2)
    add_code_block(doc, """
BubbleSort(A):
  for i = 0 .. n-2:
    for j = 0 .. n-2-i:
      compare A[j] and A[j+1]; swap if needed

MergeSort(A, l, r):
  record subproblem size r-l+1
  if l >= r: return
  sort left half; sort right half; merge and count comparisons

QuickSort(A, l, r):
  record subproblem size r-l+1
  if l >= r: return
  partition by pivot and count comparisons; sort two partitions

DPKnapsack(items, C):
  dp[0..C] = 0
  for each item i:
    for c = C downto weight[i]:
      dp[c] = max(dp[c], dp[c-weight[i]] + value[i])
""")

    add_heading(doc, "三、实验设计", 1)
    add_bullets(doc, [
        "排序数据由固定种子的 xorshift64 伪随机数生成器产生，元素范围为 0 到 1,000,000。每个规模先生成原始数组，再复制给不同排序算法，避免算法间输入不一致。",
        "冒泡排序采用固定双重循环实现，因此比较次数为 n(n-1)/2。n=100000 时不实际执行冒泡排序，结果标记为 analytical_count。",
        "合并排序和快速排序使用全局比较计数器，并在每次递归调用时输出子问题规模到 CSV 文件。",
        "背包物品重量随机生成于 [1,100]，价值随机生成于 [100,1000] 且保留两位小数。大规模实验按题目给定物品数量和三个容量测试，小规模补充实验采用 n=5、10、15、20、25，容量取总重量约 30%。",
        "蛮力法与朴素回溯法在 n>=1000 时不执行，因为其解空间为 2^n，指数级复杂度在普通计算机上不可承受；它们用于内置样例和小规模实验验证。",
        "动态规划采用一维 dp 数组；为了输出选择物品，实验在可行组合中使用位集记录决策。若估计转移次数或重构位集超过阈值，则明确标记跳过。",
        "not_executed 是由理论复杂度和实际资源限制共同导致的实验观察，不是程序错误，也不以 0 ms 参与运行时间作图。",
        "运行时间不包含随机数据生成与 CSV 写入时间；内存使用为算法核心结构的估计值。CSV 中保留 executed、validation_executed 和 not_executed 三类状态。",
    ])
    add_para(doc, "对于蛮力法和普通回溯法，虽然程序已经正确实现并通过小规模样例验证，但当 n 达到 1000 及以上时，其解空间规模为 2^n，已经远远超出普通计算机可接受范围。因此本实验在大规模输入下不再强制运行这两种算法，而是将其状态记录为 not_executed，并结合理论复杂度进行分析。该处理并非实验失败，而是算法复杂度增长率在实际计算中的直接体现。")

    add_heading(doc, "四、实验数据", 1)
    add_para(doc, "排序实验使用规模 n = 10、100、1000、2000、5000、10000、100000。n=100 的两组随机数据已保存为 csv/sorting_n100_dataset_1.csv 和 csv/sorting_n100_dataset_2.csv。")
    add_para(doc, f"0-1 背包大规模实验的 1000 个物品数据统计：重量最小 {items_stats['weight_min']}，最大 {items_stats['weight_max']}，平均 {items_stats['weight_avg']:.2f}；价值最小 {items_stats['value_min']:.2f}，最大 {items_stats['value_max']:.2f}，平均 {items_stats['value_avg']:.2f}。完整数据保存于 CSV 目录和 Excel 数据附件。")
    add_para(doc, "补充的小规模 0-1 背包实验使用同一随机生成规则，n 分别取 5、10、15、20、25，容量取该组物品总重量的约 0.3 倍。这样既能真实运行四种算法，又能观察蛮力法随 n 增大迅速变慢的趋势。")
    add_table(
        doc,
        "表3 1000 个物品数据样例（前 20 行）",
        ["物品编号", "重量", "价值"],
        [[r["item_id"], r["weight"], r["value"]] for r in items_stats["sample_rows"]],
        font_size=9.5,
    )

    add_heading(doc, "五、实验结果与分析", 1)
    add_heading(doc, "1. 排序算法比较次数", 2)
    add_table(
        doc,
        "表4 排序算法比较次数与运行时间",
        ["n", "冒泡比较次数", "冒泡状态", "合并比较次数", "快速比较次数"],
        [[r["n"], r["bubble_comparisons"], r["bubble_mode"], r["merge_comparisons"], r["quick_comparisons"]] for r in sorting],
        font_size=9.5,
    )
    insert_image(doc, CHART_DIR / "sorting_comparison_counts.png", "图1 排序算法比较次数增长趋势")
    add_para(doc, "从图1可以看到，冒泡排序的比较次数随 n 呈平方级增长；当 n 从 10000 增加到 100000 时，理论比较次数达到 4,999,950,000，已不适合在普通实验环境中实际运行。合并排序和快速排序的曲线明显更接近 n log n。快速排序在随机输入下表现良好，但其比较次数仍受枢轴划分质量影响。")

    add_heading(doc, "2. n=100 两次随机试验", 2)
    add_table(
        doc,
        "表5 n=100 两组随机数据的比较次数",
        ["试验", "数据文件", "冒泡", "合并", "快速"],
        [[r["trial"], r["dataset_file"], r["bubble_comparisons"], r["merge_comparisons"], r["quick_comparisons"]] for r in n100],
        font_size=9.5,
    )
    add_para(doc, "两次 n=100 的冒泡排序比较次数相同，原因是本实验的冒泡排序固定执行所有相邻比较，基本操作次数只由 n 决定。合并排序的比较次数略有变化，因为合并阶段左右子数组元素交错程度会影响实际比较次数。快速排序变化更明显，因为固定末元素作为枢轴时，不同随机输入会导致不同划分形态。这个现象说明复杂度分析中的输入等价类并不等于“所有同规模输入完全相同”，同一规模内仍可能存在常数和局部结构差异。")

    add_heading(doc, "3. 递归子问题规模", 2)
    rec_small = [r for r in rec_summary if to_int(r["n"]) in [10, 1000, 100000]]
    add_table(
        doc,
        "表6 递归调用规模摘要（节选）",
        ["算法", "n", "递归调用次数", "最大规模", "平均规模", "规模为1次数"],
        [[r["algorithm"], r["n"], r["recursive_call_count"], r["max_size"], r["mean_size"], r["unit_size_calls"]] for r in rec_small],
        font_size=9.3,
    )
    insert_image(doc, CHART_DIR / "recursion_call_counts.png", "图2 合并排序与快速排序递归调用次数")
    insert_image(doc, CHART_DIR / "recursion_size_distribution_n1000.png", "图3 n=1000 时递归子问题规模分布")
    add_para(doc, "合并排序的递归结构稳定，子问题规模接近均匀二分，因此递归调用次数基本由 n 决定。快速排序同样在随机输入下接近线性数量的递归调用，但子问题规模分布更分散；若枢轴长期极端偏斜，就会退化到 O(n^2)。")

    add_heading(doc, "4. 0-1 背包实验结果", 2)
    add_table(
        doc,
        "表7 0-1 背包算法执行状态汇总",
        ["算法", "验证执行", "小规模执行", "大规模执行", "大规模未执行", "处理原则"],
        status_summary,
        font_size=8.8,
    )
    add_para(doc, "表7区分了三类状态：validation_executed 表示内置正确性样例；executed 表示算法真实运行并记录了运行时间；not_executed 表示按实验设计跳过，没有伪造运行时间。后续运行时间图只使用 executed 行，未执行项不会以 0 ms 进入曲线。")
    add_table(
        doc,
        "表8 内置正确性验证结果",
        ["算法", "选择物品", "总重量", "总价值", "通过"],
        [[r["algorithm"], r["selected_ids"], r["total_weight"], r["total_value"], r["passed"]] for r in validation],
        font_size=9.5,
    )
    add_para(doc, "容量为 10，重量 [2,2,6,5,4]、价值 [6,3,5,4,6] 的内置样例中，蛮力、动态规划和回溯均得到物品 1、2、5，总价值为 15，验证了精确算法实现。贪心算法在该样例中也得到最优解，但这并不代表贪心对 0-1 背包总是最优。")
    add_table(
        doc,
        "表9 小规模背包四算法实验结果",
        ["n", "容量", "算法", "状态", "选择物品", "总重量", "总价值", "时间ms", "估计内存B"],
        small_knapsack_table(),
        font_size=7.6,
    )
    insert_image(doc, CHART_DIR / "knapsack_runtime_small_scale.png", "图4 小规模 0-1 背包四算法运行时间对比")
    add_para(doc, "小规模实验显示，动态规划、贪心法和带剪枝的回溯法在这些规模上耗时很小，而蛮力法从 n=15 到 n=25 已出现明显增长。n=25 时蛮力法需要枚举约 2^25 个子集，虽然仍能在本机完成，但耗时已经远高于其他方法。这组实验补足了大规模实验中指数级算法无法运行的证据链：不是程序不能实现，而是复杂度增长使其很快失去实用性。")
    for table_no, cap in enumerate([10000, 100000, 1000000], start=10):
        add_table(
            doc,
            f"表{table_no} 大规模背包 DP 与贪心结果汇总（容量 C={cap}）",
            ["序号", "n", "DP状态", "DP时间ms", "DP总价值", "贪心时间ms", "贪心总价值"],
            compact_knapsack_table(cap),
            font_size=8.8,
        )
    insert_image(doc, CHART_DIR / "knapsack_runtime_large_scale.png", "图5 大规模 0-1 背包运行时间对比")
    insert_image(doc, CHART_DIR / "knapsack_memory_comparison.png", "图6 0-1 背包估计内存占用对比")
    add_para(doc, "大规模运行时间图仅包含实际 executed 的动态规划和贪心法记录。对于动态规划，跳过项并没有被画成 0 ms，而是在结果表中保留 not_executed 状态和原因。动态规划的时间复杂度为 O(nC)，当 n*C 超过配置的 120,000,000 次状态转移上限时，继续强制运行会使实验时间不可控；同时，为了恢复被选择物品，本实验使用决策位集辅助重构，相关内存随 nC 增长，在大容量场景下也可能超过实际内存阈值。")
    add_para(doc, "贪心法按价值密度排序后逐个尝试装入物品，所有大规模组合都能执行，说明 O(n log n) 的启发式方法在规模扩展时有明显速度优势。但贪心法只保证得到满足容量约束的可行解，并不能保证最优。动态规划在可执行组合中可得到最优解，但大 C 会把伪多项式复杂度的成本直接放大。")
    add_para(doc, "蛮力法和普通回溯法在大规模输入下全部记录为 not_executed due to exponential complexity。这个结果并非实验失败，而是理论复杂度在真实机器上的表现：当 n 达到 1000 时，2^n 的解空间远远超过可枚举范围，继续运行既不现实，也不符合科学实验的可复现原则。")

    add_heading(doc, "六、结论", 1)
    add_bullets(doc, [
        "冒泡排序的比较次数呈 O(n^2) 增长，输入规模稍大时增长速度远快于合并排序和快速排序。",
        "合并排序具有稳定的 O(n log n) 行为，递归子问题规模规律清晰，比较次数随输入规模平稳增长。",
        "快速排序在随机输入下效率较高，但比较次数与递归规模受输入数据和枢轴划分影响，最坏情况下可能退化为 O(n^2)。",
        "动态规划能求得 0-1 背包最优解，但受容量 C 和内存记录方式影响明显，容量达到 1,000,000 时多数大规模组合不适合在普通本机环境运行。",
        "贪心算法速度最快、空间占用低，适合快速获得可行解，但不能作为 0-1 背包最优性证明。",
        "蛮力法和朴素回溯法只适合验证样例和小规模实验；大规模 not_executed 项恰好验证了 O(2^n) 理论复杂度的现实含义。",
        "本实验没有为不可执行组合伪造运行时间，跳过项与已执行项共同构成了对算法适用边界的分析依据。",
    ])

    add_heading(doc, "七、附录", 1)
    add_heading(doc, "1. 编译与运行命令", 2)
    add_code_block(doc, """
gcc -std=c11 -O2 -Wall -Wextra -o algorithm_lab.exe src/algorithm_lab.c
.\\algorithm_lab.exe 20260609
python scripts\\generate_artifacts.py
node scripts\\build_workbook.mjs
""")
    add_heading(doc, "2. 核心代码片段", 2)
    add_code_block(doc, """
uint64_t bubble_sort_count(int *a, int n);
uint64_t merge_sort_count(int *a, int n, FILE *rec_file, int n_label);
uint64_t quick_sort_count(int *a, int n, FILE *rec_file, int n_label);
KnapResult knapsack_bruteforce(const Item *items, int n, int capacity);
KnapResult knapsack_dp_1d(const Item *items, int n, int capacity);
KnapResult knapsack_greedy(const Item *items, int n, int capacity);
KnapResult knapsack_backtracking(const Item *items, int n, int capacity);
""")
    add_heading(doc, "3. 文件清单", 2)
    add_bullets(doc, [
        f"{BASE_NAME}-代码.c：C11 单文件源代码。",
        f"{BASE_NAME}-实验报告.docx：Word 实验报告草稿。",
        f"{BASE_NAME}-数据.xlsx：Excel 数据附件。",
        "csv/：排序计数、递归规模、小规模背包结果、大规模背包结果、物品数据和选择物品明细。",
        "charts/：排序、递归、背包运行时间和内存图表。",
        "README.md：项目编译、运行和复现实验说明。",
    ])

    doc.save(REPORT_PATH)


def main():
    generate_charts()
    generate_report()
    print(f"charts written to {CHART_DIR}")
    print(f"report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
