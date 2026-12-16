# Follow a running workflow

Use the monitor on a trusted local machine to watch a report change during execution. Set `REPORT` in the monitoring terminal to the absolute path of the run JSON. The standalone demo writes its final report at completion. Use [the offline view](WORKBENCH.md) for a finished repair. Start the server from the repository root in a separate terminal.

```sh
PYTHONPATH=src python3 -m agentic_portfolio.live_monitor --report "${REPORT:?set REPORT}" --port 0
```

Open the loopback URL printed by the command. The operating system selects the port. Stop the server with Ctrl+C. The server has no user authentication. Keep it on the local machine and avoid port forwarding.

## Diagnose a stale view

The [monitor](src/agentic_portfolio/live_monitor.py) polls the report and reloads the viewer when it detects a changed digest. Use the browser network panel to distinguish these cases.

| Request | What to check |
| --- | --- |
| `GET /api/run` | The saved JSON is served directly. An unavailable response can mean the first snapshot has yet to appear or the report lacks a run ID. |
| `GET /api/events` | The server verifies the adjacent SQLite journal and filters events by run ID. A standalone repair report can lack this journal. An integrity failure warrants investigation. |
| `GET /` | Reload to check whether the server can still build the view. An open tab may retain older content after an event request fails. |

Polling activity alone cannot confirm progress. Compare the latest event and report with the workflow process. For a retained snapshot, use the [offline workbench](WORKBENCH.md).
