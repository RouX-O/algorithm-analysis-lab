# Algorithm Analysis Lab

Reproducible C11 experiments for an algorithm design and analysis lab.

The project implements and measures:

- Bubble Sort
- Merge Sort
- Quick Sort
- 0-1 Knapsack by brute force
- 0-1 Knapsack by dynamic programming
- 0-1 Knapsack by greedy heuristic
- 0-1 Knapsack by backtracking

The experiment is intentionally honest about infeasible cases:

- Bubble Sort at very large `n` may be recorded analytically as `n(n-1)/2`.
- Brute-force and ordinary backtracking knapsack are executed only on validation and small-scale cases.
- Large-scale brute-force/backtracking rows are marked `not_executed` because their search space is `2^n`.
- Dynamic programming is skipped when `n*C` transitions or reconstruction memory exceed configured practical limits.
- `not_executed` rows are not plotted as `0 ms`.

## Repository Layout

```text
src/
  algorithm_lab.c          C11 implementation and CSV experiment generator
scripts/
  generate_artifacts.py    Generates charts and a local report draft from CSV files
  build_workbook.mjs       Builds a local XLSX workbook from CSV files and charts
docs/
  privacy.md               Public-repository privacy policy
csv/
  generated experiment CSV files
charts/
  generated chart PNG files
```

## Build and Run

On Windows with MinGW GCC:

```powershell
gcc -std=c11 -O2 -Wall -Wextra -o algorithm_lab.exe src\algorithm_lab.c
.\algorithm_lab.exe 20260609
```

On Linux/macOS with GCC:

```bash
gcc -std=c11 -O2 -Wall -Wextra -o algorithm_lab src/algorithm_lab.c
./algorithm_lab 20260609
```

The optional seed argument controls reproducibility. The default seed in the source is `20260609`.

## Generate Local Artifacts

The sanitized CSV files and chart PNGs in this repository are generated experiment data. Private local artifacts such as DOCX reports, XLSX submission files, ZIP packages, and course PDFs are intentionally ignored by git.

```powershell
python scripts\generate_artifacts.py
node scripts\build_workbook.mjs
```

The artifact scripts use placeholder student information by default. Keep personal reports and submission packages out of the public repository.

## Included Data

This repository includes the reproducible CSV outputs and chart images needed to audit the experiment:

- Sorting comparison counts and two `n=100` random trials.
- Merge Sort and Quick Sort recursion-size records.
- Small-scale 0-1 knapsack results for all four algorithms.
- Large-scale 0-1 knapsack results with honest `executed`, `validation_executed`, and `not_executed` status values.
- Generated item tables and selected-item detail files.

The data are randomly generated with a fixed seed and do not contain personal identifiers.

## Privacy

This public repository is intentionally sanitized. Do not commit names, student IDs, school names, teacher names, course handouts, official assignment PDFs, private reports, or packaged submissions.
