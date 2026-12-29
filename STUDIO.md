# Systematic Literature Review

Inspect exact passages from research PDFs alongside candidate fields. Screen papers and record exclusions. Use the evidence matrix to inspect whether papers are comparable.

![Desktop view](docs/preview.png)

## First run from GitHub

Use Python 3.10 in an isolated environment. Run these commands from the repository directory in PowerShell.

```powershell
python -m pip install -r requirements-studio.txt
python prepare_example.py
$env:NEWGEN_DATA = (Resolve-Path .example-data).Path
python studio.py serve
```

Open [the local app](http://127.0.0.1:8803/) and stop it with Ctrl+C. For macOS or Linux, use `export NEWGEN_DATA="$PWD/.example-data"` in place of the PowerShell assignment. In the same environment, `python studio.py run` returns JSON. The setup script is a one-time step.

The script builds three fictional papers in .example-data. The preview uses those papers. Choose Review settings for a different local folder. Save session creates review-session.json, which can be restored. An exported review.json is a list of evidence for downstream use. The full ten-paper audit needs separate source PDFs, provenance and reference data.

### Workstation setup

The development workspace keeps the larger study files outside Git. To use them, unset NEWGEN_DATA or set it to the full input directory. Some integration tests require those files and report skips on a standalone checkout.

Use the `base` environment on this workstation. From this folder, run the following in PowerShell.

```powershell
& "$HOME\anaconda3\python.exe" -B studio.py serve
```

Open [the application](http://127.0.0.1:8803/). The server binds to loopback only. Stop with Ctrl+C. Use the same interpreter for batch operation and tests.

```powershell
python studio.py run
python studio.py run --request request.json --out result.json
python -m unittest -v test_engine
```

The first batch command uses the reference workflow. The second reads a UTF-8 JSON object and creates a new file. The default data location is two levels above this repository under `datasets/03`. Set NEWGEN_DATA to override. Keep sensitive source files, outputs and large weights outside Git.

Use Review settings for a PDF directory and a research question. An empty path uses the configured example folder. Choose Health for the older physical activity review or Finnish organizations for report extraction. Click a suggested quote, inspect its page and explicitly accept it. You can also select a different candidate, or paste a passage from Page text into the selected field. Save a session before leaving. Restore session expects the downloaded session JSON.

For batch use, try `python aislr.py --input_folder ./PDFs --output_folder ./Texts --preset health`. The online historical script is kept separately under legacy. The new workflow is offline and extractive. Example JSON request `{"op":"review","preset":"energy","question":"Which market was evaluated?"}`. Set path to a local folder to use your own PDFs. Export checks file digests and page evidence and refuses to replace existing outputs. Source URLs and versions are in datasets/03/provenance.json. The ten manual anchors are used only by tests.

## Evidence and limits

9 tests passed with the full reference inputs. The interface opens a saved example only when the PDF set, code and parser fingerprints match. The CLI and custom reviews recompute. To audit every field run `python audit_example.py`. Add --prepare to create the cache if it is absent. The audit rendered all 78 candidate highlights and identified two unresolved fields in 2209.13411.pdf. Select either unresolved field and use Page text to add a manually located passage. Across 236 pages from ten papers, ten manually selected quotes were located on their original pages. For targeted paraphrases the first suggestion included six exact quotes, rising to eight in the first five. This is exploratory. The energy batch exported ten text reports, a workbook and JSON.

**Remaining work.** Human review is needed for extraction and comparability. Scans require external OCR. Organization mode covers structured single-line entries only. Validate additional domains independently.

Browser measurements and screenshots for this workstation are in the programme evidence folder under 03. The screenshot is a local example. See [the plan](PLAN.md) for source lineage and intended validation. Preserve attribution to Juhani Merilehto and JAMK Likes Institute. The original authors and institutions assume no liability for results. Original notices and dataset restrictions continue to apply.
