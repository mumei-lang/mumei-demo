# Audit-only starter

Copy this directory's **contents**, including the hidden workflow, into
your consumer repository root:

```sh
cp -a templates/audit-only-starter/. /path/to/consumer-repo/
```

The sample audits `src/example.py`. Point `code-file` and `language` in
`.github/workflows/mumei-audit.yml` at your source, review the immutable
action pin and Mumei version, then open a pull request or dispatch the
workflow. The hosted runner installs the toolchain; neither local builds
nor LLM secrets are needed. This starter intentionally does not adopt a
baseline, request migration evidence, or verify a generated proof.

The `audit` job enforces `--fail-on high-confidence`. The
`verify-downloaded-evidence` job independently downloads
`mumei-audit-evidence` and checks the audit JSON and SARIF envelope even
when the audit fails (unless it is cancelled). The checker validates file
presence and basic format; it is not a proof, a digest/signature check,
or a substitute for the audit verdict. To re-check a downloaded folder:

```sh
python3 verify_audit_artifact.py evidence
```

SARIF **file generation** is independent of uploading to GitHub code
scanning. The starter defaults to `upload-sarif: "false"` and requests no
`security-events: write` permission, so it does not require GitHub
Advanced Security (GHAS) on a private repository. If your repository and
event support code scanning, opt in by changing it to `"true"` and
adding `security-events: write` to the audit job's permissions while
retaining `contents: read`. Code scanning is a presentation channel;
leave the artifact check and the finding gate in place.
