import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const __filename = fileURLToPath(import.meta.url);
const root = path.resolve(path.dirname(__filename), "..");
const csvDir = path.join(root, "csv");
const chartDir = path.join(root, "charts");
const outPath = path.join(root, "algorithm-analysis-lab-data.xlsx");

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"' && text[i + 1] === '"') {
        field += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (ch !== "\r") {
      field += ch;
    }
  }
  if (field.length || row.length) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

async function readCsv(relPath) {
  const text = await fs.readFile(path.join(root, relPath), "utf8");
  const rows = parseCsv(text);
  return rows.map((r) => r.map((v) => {
    if (/^-?\d+(\.\d+)?$/.test(v) && !/^0\d/.test(v)) return Number(v);
    return v;
  }));
}

function rangeFor(rows) {
  const rowCount = rows.length;
  const colCount = Math.max(...rows.map((r) => r.length));
  return { rowCount, colCount };
}

function normalizeRows(rows) {
  const cols = Math.max(...rows.map((r) => r.length));
  return rows.map((r) => {
    const copy = [...r];
    while (copy.length < cols) copy.push("");
    return copy;
  });
}

function styleHeader(sheet, cols) {
  const header = sheet.getRangeByIndexes(0, 0, 1, cols);
  header.format = {
    fill: "#1F4D78",
    font: { bold: true, color: "#FFFFFF" },
    wrapText: true,
    horizontalAlignment: "center",
    verticalAlignment: "center",
  };
}

function setDataSheet(workbook, name, rows, opts = {}) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  const normalized = normalizeRows(rows);
  const { rowCount, colCount } = rangeFor(normalized);
  const range = sheet.getRangeByIndexes(0, 0, rowCount, colCount);
  range.values = normalized;
  range.format = {
    font: { name: "Times New Roman", size: opts.fontSize ?? 10 },
    wrapText: false,
  };
  styleHeader(sheet, colCount);
  sheet.freezePanes.freezeRows(1);
  const used = sheet.getRangeByIndexes(0, 0, rowCount, colCount);
  used.format.borders = { preset: "all", style: "thin", color: "#D9D9D9" };
  for (let c = 0; c < colCount; c++) {
    sheet.getRangeByIndexes(0, c, rowCount, 1).format.columnWidthPx = opts.widthPx?.[c] ?? 120;
  }
  return sheet;
}

async function addImage(sheet, filename, row, col, widthPx, heightPx) {
  const bytes = await fs.readFile(path.join(chartDir, filename));
  const dataUrl = `data:image/png;base64,${bytes.toString("base64")}`;
  sheet.images.add({
    dataUrl,
    anchor: {
      from: { row, col },
      extent: { widthPx, heightPx },
    },
  });
}

const workbook = Workbook.create();

const summary = workbook.worksheets.add("Summary");
summary.showGridLines = false;
summary.getRange("A1:H1").merge();
summary.getRange("A1").values = [["算法设计与分析实验数据附件"]];
summary.getRange("A1").format = {
  fill: "#0B2545",
  font: { bold: true, color: "#FFFFFF", size: 16, name: "Times New Roman" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
summary.getRange("A3:B12").values = [
  ["Student", "student-id student-name"],
  ["随机种子", 20260609],
  ["C 标准", "C11"],
  ["排序规模", "10, 100, 1000, 2000, 5000, 10000, 100000"],
  ["小规模背包", "n=5,10,15,20,25；容量约为总重量 30%；四种算法均执行"],
  ["背包物品规模", "按题面列表，包含重复的 40000 项"],
  ["背包容量", "10000, 100000, 1000000"],
  ["说明", "not_executed 不填充虚假运行时间，运行时间图仅使用 executed 行"],
  ["GitHub 占位", "https://github.com/your-username/algorithm-analysis-lab"],
  ["生成时间", new Date().toISOString()],
];
summary.getRange("A3:B12").format = {
  font: { name: "Times New Roman", size: 10 },
  wrapText: true,
};
summary.getRange("A3:A12").format = { fill: "#E8EEF5", font: { bold: true } };
summary.getRange("A3:B12").format.borders = { preset: "all", style: "thin", color: "#D9D9D9" };
summary.getRange("A:A").format.columnWidthPx = 130;
summary.getRange("B:B").format.columnWidthPx = 560;

await addImage(summary, "sorting_comparison_counts.png", 14, 0, 620, 368);
await addImage(summary, "knapsack_runtime_small_scale.png", 14, 5, 650, 368);
await addImage(summary, "knapsack_runtime_large_scale.png", 35, 0, 650, 368);
await addImage(summary, "knapsack_memory_comparison.png", 35, 5, 650, 368);

setDataSheet(workbook, "Sorting_Counts", await readCsv("csv/sorting_counts.csv"), {
  widthPx: [90, 150, 130, 120, 150, 120, 150, 120],
});
setDataSheet(workbook, "N100_Trials", await readCsv("csv/sorting_n100_trials.csv"), {
  widthPx: [80, 250, 150, 150, 150],
});
setDataSheet(workbook, "Recursion_Summary", await readCsv("csv/recursion_summary.csv"), {
  widthPx: [130, 90, 160, 120, 120, 120, 130],
});
setDataSheet(workbook, "Knapsack_Results", await readCsv("csv/knapsack_results.csv"), {
  fontSize: 9,
  widthPx: [80, 100, 100, 155, 130, 120, 120, 140, 135, 170, 330, 380],
});
setDataSheet(workbook, "Small_Knapsack", await readCsv("csv/small_knapsack_results.csv"), {
  fontSize: 9,
  widthPx: [80, 80, 100, 120, 155, 110, 220, 110, 110, 120, 130, 160, 330, 230],
});
setDataSheet(workbook, "Execution_Summary", await readCsv("csv/knapsack_execution_summary.csv"), {
  fontSize: 10,
  widthPx: [140, 130, 130, 130, 145, 360],
});
setDataSheet(workbook, "Items_1000", await readCsv("csv/items/knapsack_items_1000.csv"), {
  widthPx: [110, 110, 120],
});

const charts = workbook.worksheets.add("Chart_Images");
charts.showGridLines = false;
charts.getRange("A1:H1").merge();
charts.getRange("A1").values = [["图表汇总"]];
charts.getRange("A1").format = {
  fill: "#1F4D78",
  font: { bold: true, color: "#FFFFFF", size: 14 },
  horizontalAlignment: "center",
};
await addImage(charts, "sorting_comparison_counts.png", 2, 0, 650, 386);
await addImage(charts, "recursion_size_distribution_n1000.png", 2, 6, 650, 386);
await addImage(charts, "knapsack_runtime_small_scale.png", 24, 0, 650, 368);
await addImage(charts, "knapsack_runtime_large_scale.png", 24, 6, 650, 368);
await addImage(charts, "knapsack_memory_comparison.png", 46, 0, 650, 368);

const preview = await workbook.render({
  sheetName: "Summary",
  autoCrop: "all",
  scale: 1,
  format: "png",
});
await fs.writeFile(
  path.join(chartDir, "workbook_summary_preview.png"),
  new Uint8Array(await preview.arrayBuffer()),
);

const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 50 },
  summary: "formula error scan",
});
console.log(errors.ndjson);

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outPath);
console.log(`saved ${outPath}`);
