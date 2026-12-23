# CI: Nightly wheel builds are failing

State: closed. Comments shown: 1 of 1.

## Body

The scheduled wheel build failed, so no nightly wheels were uploaded.
This issue is managed by the `report_failure` job in
`.github/workflows/wheels.yml` and closes on the next passing night.
Closing it by hand while builds still fail opens a new one on the next failing night.

Failing run: https://github.com/pandas-dev/pandas/actions/runs/51238129440

## Comment 1 (member)

Looks iike some timeout in https://github.com/pandas-dev/pandas/actions/runs/51238129440/job/158268308493, closing
