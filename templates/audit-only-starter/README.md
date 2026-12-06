# Audit-only starter

For a new, empty consumer repository, copy this directory's
**contents**, including the hidden workflow, into its root. Run this from
the `mumei-demo` checkout:

```sh
cp -a templates/audit-only-starter/. /path/to/consumer-repo/
```

For an existing repository, copy only `.github/workflows/mumei-audit.yml`
and `verify_audit_artifact.py` to the corresponding locations. Review
any existing files at those paths rather than overwriting them, and
merge the output ignore rules into your existing `.gitignore`.
The sample audits `src/example.py`; point `code-file` and `language`
at your own source when you skip the sample.

Review the action commit pins and Mumei version, commit and push the
files, and confirm GitHub Actions is enabled and allows the referenced
actions. Open a pull request, or use **Actions → Mumei audit → Run
workflow** once the workflow is on the default branch. The hosted runner
installs the toolchain; neither local builds nor LLM secrets are needed.
The workflow's direct action references are commit-pinned. The pinned
Mumei composite manages its own nested dependencies. This starter does
not adopt a baseline, request migration evidence, or verify a proof.

The `audit` job enforces `--fail-on high-confidence`. The
`verify-downloaded-evidence` job independently downloads
`mumei-audit-evidence` and checks the audit JSON and SARIF envelope even
when the audit fails (unless it is cancelled). The checker validates file
presence and basic format; it is not a proof, a digest/signature check,
or a substitute for the audit verdict. To re-check manually, download
`mumei-audit-evidence` from the workflow run's **Artifacts** section and
extract it so `evidence/audit.json` and `evidence/audit.sarif` are direct
children of the `evidence` directory. Run from the consumer root:

```sh
python3 verify_audit_artifact.py evidence
```

If no supported source matched `code-file` and `language`, the checker
reports `no_sources_audited` for the well-formed error artifacts, not
`validated`. The audit job still fails because no source was audited.
Correct the target or language before relying on the audit.

SARIF **file generation** is independent of uploading to GitHub code
scanning. The starter defaults to `upload-sarif: "false"` and requests no
`security-events: write` permission, so it does not require GitHub
Advanced Security (GHAS) on a private repository. If your repository and
event support code scanning, opt in by changing it to `"true"` and
adding `security-events: write` to the audit job's permissions while
retaining `contents: read`. Code scanning is a presentation channel;
leave the artifact check and the finding gate in place.
