# Sample casino (test fixture)

A deliberately small online slot platform used to test the GLI readiness MCP.
It is **not** real gaming software. Known gaps are planted on purpose; the expected
findings are in `expected/expected_findings.json` (v1) and `expected/expected_findings_v2.json`
(after the fixes in `casino_v2/`).

## Run it

With the catalogue built, start the server over HTTP and run the review script:

```bash
cd server
GLI_MCP_API_KEYS=test GLI_MCP_SIGNING_KEYS="test:$(openssl rand -hex 32)" python3 -m gli_mcp.server --transport http &
NO_PROXY=localhost,127.0.0.1 python3 ../examples/sample-casino/run/review_run.py "http://127.0.0.1:8000/mcp?key=test"
```

The script sends the findings in `run/findings_v1.json`, builds a package, then re-checks `casino_v2` against it
(`run/findings_v2.json`) and compares every status and change label with `expected/`. Packages go to `output/`.

The findings in `run/` were written by the same people who planted the gaps, so this tests the tool flow, not an
assistant's ability to find gaps on its own. To try that, point your assistant at `casino/` and compare its
findings with `expected/expected_findings.json`.
