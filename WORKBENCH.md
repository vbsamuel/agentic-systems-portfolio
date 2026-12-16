# Inspect a run offline

After [checking the repair report](QUICKSTART.md#check-the-result), use the same `REPORT` variable. For an integrated run, set it to the saved run JSON instead. From the repository root, create a private directory for the HTML file.

```sh
VIEW="$(mktemp -d)/run.html"
PYTHONPATH=src python3 -m agentic_portfolio.workbench --report "${REPORT:?set REPORT}" --output "$VIEW"
```

Open the printed HTML path in a local browser. The viewer reads the saved report without contacting a model. It embeds the evidence and can expose source text and validation output. Rebuild it to see subsequent changes. Omitting `--report` creates an empty view marked unverified.

## Read the evidence

- **Establish provenance.** For `run.json`, the [viewer](src/agentic_portfolio/workbench.py) looks beside it for `run.events.sqlite3`. It checks the journal chain before loading events. Without a journal it derives order from report entries. Inferred links cannot establish causal parentage.
- **Inspect the repair.** Compare the proposal, reported approval digest, diff and independent validation output. Check the recorded candidate ref against Git. A digest match on screen alone cannot establish who approved the edit.
- **Investigate gaps.** Search by event identifier or payload text. Where available, switch from paired operations to native events and inspect the parent and completion records. An incomplete call leaves the outcome unresolved.

A report without recorded events stays unverified. If journal verification fails, preserve the original files and investigate the failure. Removing the journal discards evidence. The [viewer tests](tests/test_workbench.py) exercise empty input, unsupported success claims and journal tampering.
