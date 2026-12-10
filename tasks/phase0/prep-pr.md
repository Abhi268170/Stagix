## Summary

The repo had no tests and no report to test with. This adds a generated, fully synthetic Qualys WAS report and three smoke tests on top of it, plus a `CLAUDE.md` with the install, run and test commands.

```diff
 .
 ├── app.py
 ├── qualys_to_docx.py
+├── CLAUDE.md                 # commands, layout and rules for coding agents
+├── pytest.ini                # puts the repo root on the import path
+├── requirements-dev.txt      # requirements.txt + pytest + reportlab
+├── tests/
+│   ├── make_sample_pdf.py    # builds the synthetic report (also a CLI)
+│   ├── conftest.py           # sample_pdf fixture
+│   └── test_smoke.py         # parser, DOCX generator, upload flow
 ├── .dockerignore             # now also excludes the test files
 └── .gitignore                # now also excludes .pytest_cache/
```

The sample is generated at test time and never stored, so `*.pdf` stays git-ignored and no real scan report can end up in the repo. It has four findings written out of order, one "Information Gathered" entry and repeating page headers and footers, which exercises sorting, filtering and page-chrome stripping.

No application code changes.

## Evidence

- **Before:** `pytest` collected nothing; `scripts/check_pdfs.py` needs a `reference_docs/` folder that is not in the repo.
  **After:** on Python 3.11

```text
$ pytest -q
...                                                                      [100%]
3 passed in 1.78s
```

```text
test_parse_sample_report            header fields, 4 findings in severity order, fields of the first finding
test_generate_docx_from_sample      title, scan date, totals and numbered headings in the DOCX
test_upload_convert_and_download    GET /, POST /convert with the sample, then the download link
```

The upload flow was also driven in headless Chromium against `python app.py`: the result page showed the application name and four finding rows.

## Merge Danger

**Door:** two-way

Additive files only; reverting the commit removes them.

**Blast Radius:** none

The production image is unchanged in behaviour: `.dockerignore` keeps the test files out of it. `reportlab` is a dev-only dependency and needs Python 3.9 or newer.
