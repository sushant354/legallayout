# PDF to HTML Diff-Based Test

This directory contains a comprehensive diff-based test suite for the PDF parser and converter.

## Directory Structure

```
test/
├── TestPdfToHtmlDiff.py      # Main test script
├── test_cases.csv            # Test configuration file
├── test_pdfs/                # Place your test PDF files here
├── test_judgment_cases.csv   # Test configuration file for judgment PDFs
├── test_judgment_pdfs/       # Place your judgment PDF files here
├── expected_html/            # Baseline HTML outputs (auto-generated)
├── actual_html/              # Generated HTML outputs during tests
├── diff_results/             # Diff files when outputs don't match
└── README_diff_test.md       # This file
```

`test_cases.csv`/`test_pdfs/` and `test_judgment_cases.csv`/`test_judgment_pdfs/` are two independent, equally-weighted CSVs registered together (`TestPdfToHtmlDiff.csv_registry`) and run together by default - `--csv test_cases.csv` (repeatable) runs only one of them by filename. They share the same column schema (see below) with one exception: `test_judgment_cases.csv` has no `font_names` column, since `-fn`'s font-name spans are html-only and have nowhere to attach in the judgment pipeline's output (`HTMLBaseBuilder`, a class of its own rather than a subclass of `HTMLBuilder`).

## How to Use

### 1. Add Test PDFs
Place your PDF test files in the `test_pdfs/` directory:
```bash
cp your_test_file.pdf test/test_pdfs/
```

### 2. Configure Test Cases
Edit the `test_cases.csv` file to define your test cases with specific parameters:

#### CSV Format
```csv
filename,pdf_type,is_amendment,start_page,end_page
sample1.pdf,acts,false,,
sample2.pdf,sebi,true,5,10
sample3.pdf,,false,,
legal_doc.pdf,acts,true,1,20
regulations.pdf,sebi,false,3,
```

#### CSV Columns:
- **filename**: Name of the PDF file in `test_pdfs/` directory (required)
- **pdf_type**: Processing type - `acts`, `sebi`, or empty for default (optional)
- **is_amendment**: Set to `true` if PDF contains amendments, `false` otherwise (optional)
- **start_page**: Starting page number for processing (optional)
- **end_page**: Ending page number for processing (optional)
- **font_detect**: Whether the font classifier (`machinelearning/`, i.e. *not*
  `-nfd`) is allowed to place the fonts that neither their name nor a
  `font_conv` mapping places (optional). **Blank means true**, unlike every
  other boolean column here, because detection is on in the pipeline itself: a
  row only writes `false` to turn it off, which a case whose fonts are all
  placed by name wants (`Kannada-Nudi.pdf`), while `union_hindi.pdf` depends on
  detection and leaves it blank
- **font_lang**: Which of the models in `model/` the font classifier is, named
  by the language of the text this pdf's fonts draw, i.e. `-fl` (optional,
  default `hin` -> `eng_hin_fonts.pkl`). The six kannada rows write `kan` ->
  `eng_kan_fonts.pkl`, whose classes are the kannada fonts (`nudi`, `nudiuni`,
  `tunga`, `aklite`, ...) rather than the devanagari ones. It does nothing on a
  row that also turns `font_detect` off (`Kannada-Nudi.pdf`, which is named here
  anyway so that turning detection back on there picks the right model), and
  nothing on a document whose fonts are all placed by name or by the ToUnicode
  repair - which is every kannada case as it stands, so none of their baselines
  moved when they were switched to it
- **font_names**: Whether the pdf font each run of text is drawn in is named in
  the output, i.e. `-fn` (optional, default false). Html output only, so it does
  nothing for the `acts`/`sebi_circulars` rows, which are written as bluebell,
  and the column does not exist at all in `test_judgment_cases.csv` for the
  same reason - judgments go through `JudgmentBuilder` (on `HTMLBaseBuilder`), not `HTMLBuilder`.
  `lsdebate.pdf` is the case that covers it, and it covers `data-detected-font`
  with it: it leaves `font_detect` blank (i.e. on), so the fonts detection is
  run on carry the model's verdict in the baseline beside their pdf font name
- **server_root**: Web server document root for IIIF manifest URLs, i.e. `-sr`
  (optional). **Keep it relative**: it is resolved against the repository, not
  the current directory, so `.` means the repo is the server root and the
  manifest URLs carry `test/actual_html/...` on every machine. An absolute path
  is taken as given and only works where the repo really sits under it, which
  makes the case fail everywhere else (`output_dir is not located within
  server_root`)
- **ocr_engine_pdf_parser**: `-op` — which engine parses a `scanned_copy` row's
  page text, `chromelens` or `tesseract` (optional; present in both csvs).
  Blank leaves the pipeline's own default in place (`chromelens` for
  `egazette`/`acts`/`sebi_circulars`, `tesseract` otherwise); a value forces
  that engine regardless of `pdf_type`. Two rows for the same PDF that differ
  only in this column get distinct reported names (`_op-<value>` appended to
  the base name) so their baselines don't collide - see `csl1.pdf` in
  `test_cases.csv` for an example (one row left blank to exercise the default
  `chromelens` path, one forcing `tesseract`)

- **header_patterns**: `-hp` — where a `judgments` row's header (`pre_header`)
  ends is looked for with these patterns first, before the built-in tiers
  (optional; the last column of both csvs, **empty on every row**, and a
  blank or missing cell leaves the pipeline's own logic untouched). Either one
  source name (`delhi`) or a comma separated list of pattern names, each
  optionally `name@guard` or `re:<regex>` (`oral_order,order_start,judge_start`);
  quote the cell when it holds commas. Every source and how to pass it:
  `header_patterns_by_source.txt`. Only `judgments` rows use it

### 3. Run the Diff Test
```bash
# Run from project root directory
python -m unittest test.TestPdfToHtmlDiff

# Or run the test file directly
python test/TestPdfToHtmlDiff.py
```

### 4. Run Only Some of the Cases

The full CSV takes a long time, so a single case can be picked out with
`--cases` (or the `DIFF_TEST_CASES` environment variable, which is the way to
do it when running through `python -m unittest`):

```bash
# just one case
python test/TestPdfToHtmlDiff.py --cases sebi1
DIFF_TEST_CASES=sebi1 python -m unittest test.TestPdfToHtmlDiff

# several of them
python test/TestPdfToHtmlDiff.py --cases sebi1 tnact2 act1
DIFF_TEST_CASES=sebi1,tnact2,act1 python -m unittest test.TestPdfToHtmlDiff

# everything whose name matches a glob
python test/TestPdfToHtmlDiff.py --cases 'sebicirculars*'
DIFF_TEST_CASES='sebicirculars*' python -m unittest test.TestPdfToHtmlDiff
```

A case can be named in any of these ways, and the match is case insensitive:

| Form | Example | Picks |
|------|---------|-------|
| File name | `tnact.pdf` | that csv row |
| File stem | `sebi1` | `sebi1` **and** `sebi1_scanned` |
| Reported name | `changeofnames_scanned` | only the scanned row |
| Glob | `sebi*`, `*table*` | every row that matches |

A stem picks up every csv row using that PDF, so the two rows a single PDF can
have (a normal one and a `scanned_copy` one) are both selected by `sebi1`. Use
the reported name, the one the test report and the output file use, to single
one of them out.

Nothing selected means the whole CSV runs, so the default is unchanged. If a
name matches nothing, the run prints the list of available case names instead
of quietly doing nothing.

### 5. Run Only Some of the CSVs

`--cases` picks rows; `--csv` (repeatable) picks whole CSVs by filename, out of
the registered set (`test_cases.csv`, `test_judgment_cases.csv`). Default is
every registered CSV:

```bash
python test/TestPdfToHtmlDiff.py --csv test_judgment_cases.csv
python test/TestPdfToHtmlDiff.py --csv test_cases.csv --csv test_judgment_cases.csv
```

Output for both always goes to the same `actual_html/`/`expected_html/`/
`diff_results/` directories regardless of which CSV(s) are selected.

### 6. Control How Many PDFs Convert at Once

PDFs are converted in parallel worker processes, 4 at a time by default. Use
`--workers` (or the `DIFF_TEST_WORKERS` environment variable) to change that:

```bash
python test/TestPdfToHtmlDiff.py --workers 8
DIFF_TEST_WORKERS=8 python -m unittest test.TestPdfToHtmlDiff

# converting one at a time, e.g. to read the logs or to debug a crash
python test/TestPdfToHtmlDiff.py --workers 1
```

The default is capped at 4 rather than at the core count because the OCR paths
load a model of their own in every worker process, which costs memory. Raise it
if the machine has the RAM for it, and lower it to 1 when the interleaved log
output of several PDFs at once gets in the way. The output is identical either
way; only the wall clock time changes.

`--cases` and `--workers` combine, which is the quickest way to iterate on one
document:

```bash
python test/TestPdfToHtmlDiff.py --cases sebi1 --workers 1
```

## What the Test Does

1. **Reads CSV Configuration**: Loads test cases from `test_cases.csv` with specific parameters for each PDF

2. **Processes PDFs**: Uses `Main.parsePDF()` and `Main.buildHTML()` to convert each PDF to HTML with the configured parameters. Every PDF is converted first, several at a time in worker processes of their own, and only then are the outputs compared

3. **Creates Baselines**: On first run, generates baseline HTML files in `expected_html/`

4. **Compares Output**: On subsequent runs, compares new output against baselines

5. **Generates Diffs**: Creates diff files in `diff_results/` when output changes

6. **Reports Results**: Generates a test report showing which PDFs passed/failed

## Test Features

- **CSV Configuration**: Configure test parameters for each PDF individually
- **Parameter Support**: Test with different PDF types, amendment flags, and page ranges
- **Case Selection**: Run a single case, a few of them, or a glob, instead of the whole CSV (`--cases`)
- **Parallel Conversion**: Convert several PDFs at once, or one at a time while debugging (`--workers`)
- **Baseline Management**: Auto-creates baseline files on first run
- **Diff Generation**: Creates unified diff files for changed outputs
- **Flexible Naming**: Output files include configuration parameters for easy identification
- **Error Handling**: Tests edge cases like missing files
- **Comprehensive Reporting**: Detailed test reports with pass/fail status and configuration details

## Interpreting Results

### PASS
- HTML output matches the expected baseline exactly
- No changes in the conversion logic

### DIFF
- HTML output differs from baseline
- Check the diff file in `diff_results/` to see what changed
- May indicate:
  - Bug fixes that improved output
  - Regressions that broke functionality
  - Intentional changes that require updating baselines

## Updating Baselines

When you make intentional changes to the conversion logic:

1. Review the diff files to ensure changes are correct
2. Delete the corresponding file(s) in `expected_html/`
3. Re-run the test to generate new baselines

```bash
# Update baseline for specific PDF, re-running just that case
rm test/expected_html/your_file.html
python test/TestPdfToHtmlDiff.py --cases your_file

# Update all baselines
rm test/expected_html/*.html
python -m unittest test.TestPdfToHtmlDiff
```

## Example Workflow

```bash
# 1. Add test PDFs
cp sample1.pdf sample2.pdf test/test_pdfs/

# 2. Configure test cases in CSV
echo "filename,pdf_type,is_amendment,start_page,end_page" > test/test_cases.csv
echo "sample1.pdf,acts,false,," >> test/test_cases.csv
echo "sample2.pdf,sebi,true,5,10" >> test/test_cases.csv

# 3. Run test (creates baselines on first run)
python -m unittest test.TestPdfToHtmlDiff

# 4. Make changes to conversion code
# Edit source/Main.py, source/Page.py, etc.

# 5. Run test again to detect changes
python -m unittest test.TestPdfToHtmlDiff

# 6. Review diff results
cat test/diff_results/sample1_type-acts_diff.html

# 7. Update baselines if changes are correct
rm test/expected_html/sample1_type-acts.html
python -m unittest test.TestPdfToHtmlDiff
```

## CI/CD Integration

This test is designed for continuous integration:

```bash
# In your CI pipeline
python -m unittest test.TestPdfToHtmlDiff
```

The test will fail if any PDF output changes, helping catch regressions early.