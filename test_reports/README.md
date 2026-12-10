# Verification records

The two iteration JSON files preserve the checks, environment and limitations recorded during earlier iterations. Iteration 1 covered the initial dashboard. Iteration 2 covered the multi-store, alerting and planning features. Their counts belong to those individual runs.

For the current revision, open the [GitHub Actions runs](https://github.com/vj0212/Ventory_Plus/actions/workflows/ci.yml) and select the commit you want to verify. The dashboard browser job runs Chromium against the built UI and a running FastAPI service with MongoDB. It checks store switching, an airport-specific dish and the optimiser explanation. A second scenario switches the live forecast model and compares all three ingredient models in the planner. The shell and Windows launcher checks run from an extracted ZIP in a path containing spaces. The Windows job also starts the dashboard and checks its API.

## Reproduce the browser check

1. Start the local dashboard using [SETUP.md](../SETUP.md).
2. From the repository root run the following commands with Node and Yarn installed.

```sh
cd tests
yarn install --frozen-lockfile
yarn playwright install chromium
yarn playwright test --project=desktop
```

The default URL is `http://127.0.0.1:8001`. Set `VENTORY_BASE_URL` to test another running instance. Results are written to `tests/test-results/results.json`. CI uploads this directory, including the trace and screenshot for a failed browser test.
