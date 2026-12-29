# 03 · Systematic Literature Review

## Purpose and compatibility

Extend full-text screening into a verifiable evidence matrix. Retain the original health-sciences screening and organization extraction presets, folder CLI and exports.

## Implementation

Editorial split view with passage links, duplicate detection, screening decisions, exclusion notes and editable questions. Preserve PDF page provenance, text and structured exports. Local retrieval first, manual review always.

Extend llm-literature-review-tool on a local new-gen branch. Preserve the upstream base and keep original command entry points working.

Use the same tested Python core for the loopback web app and batch CLI. Keep long jobs away from interaction handlers. Persist reproducible outputs and never silently substitute fixtures for missing inputs.

## Milestones and evidence

1. Inspect upstream code, pin data, record baseline and risks.
2. Test the computation and file interfaces independently of the browser.
3. Build the interface around a representative real example.
4. Verify edge cases, run offline, measure time and memory, inspect desktop and mobile layouts.
5. Record reproducible commands, screenshots, limitations and the next step. Commit locally.

Ten actual papers. Manually check source quotes and extraction errors, distinguish missing data from extraction failure and flag incomparable measures. Check blank PDFs and multi-page evidence.

## Source revisions

- [llm-literature-review-tool](https://github.com/juhanimerilehto/llm-literature-review-tool/tree/3882ddf0076b1ff2c1df4e532c305bc3dfe8ca66) · master · `3882ddf0076b1ff2c1df4e532c305bc3dfe8ca66`
- [simple-pdf-analysis](https://github.com/juhanimerilehto/simple-pdf-analysis/tree/01a70232495a735085a6e2cb879632cb9fca2974) · main · `01a70232495a735085a6e2cb879632cb9fca2974`
- [cognitive-externalizer](https://github.com/juhanimerilehto/cognitive-externalizer/tree/ecb22be1646afbb77919f9574cdc0ce77a0a291f) · main · `ecb22be1646afbb77919f9574cdc0ce77a0a291f`

Retain attribution and source-specific notices. Do not publish external data, private inputs or model weights as code.
Current status · Verified. Human review is needed for extraction and comparability. Scans require external OCR. Organization mode covers structured single-line entries only. Validate additional domains independently.

Review build · Keep large files, private sources and full study inputs separate. Use the new-gen review branch without changing the existing default branch.
