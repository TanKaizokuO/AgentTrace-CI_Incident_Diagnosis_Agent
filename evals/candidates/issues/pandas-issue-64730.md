# BLD|CI: Failing to Build Wheels on macosx_x86_64

State: closed. Comments shown: 3 of 3.

## Body

The CI is showing errors when building on macosx_x86_64 due to old target MacOS version, where our CI is generally targetting MacOS<11 and libunwind has a minimum target of 14.0. Examples:

- https://github.com/pandas-dev/pandas/actions/runs/23311464216/job/67799755361?pr=64709#step:8:11010
- https://github.com/pandas-dev/pandas/actions/runs/23313558207/job/67807074469#step:8:11044
- https://github.com/pandas-dev/pandas/actions/runs/23313558207/job/67807074469#step:8:11026
- https://github.com/numpy/numpy/actions/runs/23318473602/job/67823964784#step:7:2063 (This is in NumPy, but the error is the same) 

Adding the environment variable `MACOSX_DEPLOYMENT_TARGET="14.0"` seems to solve the problem.

## Comment 1 (member)

Possibly due to Github-hosted macos runners updating something https://github.com/actions/runner-images/issues/13817

Edit: And https://github.com/actions/runner-images/issues/13827 linked in that above issue where clang changed

## Comment 2 (member)

This issue probably will be resolved when GitHub update it's macos-intel runner. I think it's better to wait on https://github.com/actions/runner-images/issues/13817 than enforcing a macOS target.

## Comment 3 (member)

Their rollback solved this issue.
