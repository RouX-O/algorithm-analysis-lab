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
  .gitkeep                 Generated CSV files are ignored by default
charts/
  .gitkeep                 Generated chart images are ignored by default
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

The generated CSV, charts, DOCX, XLSX, and ZIP files are local artifacts and are ignored by git.

```powershell
python scripts\generate_artifacts.py
node scripts\build_workbook.mjs
```

The artifact scripts use placeholder student information by default. Keep personal reports and submission packages out of the public repository.

## Privacy

This public repository is intentionally sanitized. Do not commit names, student IDs, school names, teacher names, course handouts, official assignment PDFs, private reports, or packaged submissions.
