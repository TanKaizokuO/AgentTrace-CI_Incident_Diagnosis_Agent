# CI/Github Action Failed to extract archive: /home/runner/.cache/uv/.tmppavima/extracted

State: closed. Comments shown: 8 of 38.

## Body

Hello, 

There is this small error that occurs only in the first CI run. When the CI is run the first time it says failed to extract archive (pointing to the .cache directory).

```
  Caused by: Failed to build: bluecellulab @ file:///home/runner/work/BlueCelluLab/BlueCelluLab/.tox/.tmp/package/1/bluecellulab-0.0.1.dev1.tar.gz
  Caused by: Failed to extract archive: /home/runner/.cache/uv/.tmppavima/extracted
  Caused by: failed to unpack `/home/runner/.cache/uv/.tmppavima/extracted/bluecellulab-0.0.1.dev1/tests/examples/circuit_sonata_quick_scx_multi_circuit/components/CircuitB/mo`
  Caused by: failed to unpack `bluecellulab-0.0.1.dev1/tests/examples/circuit_sonata_quick_scx_multi_circuit/components/CircuitB/mo` into `/home/runner/.cache/uv/.tmppavima/extracted/bluecellulab-0.0.1.dev1/tests/examples/circuit_sonata_quick_scx_multi_circuit/components/CircuitB/mo`
  Caused by: Is a directory (os error 21)
```

When I restart the CI in the 2nd attempt, it works perfectly fine. This pattern repeats in every CI run. First one fails, the second one succeeds.

here are the CI logs. The uv version, Python version and the other dependencies are all listed in the logs below.
https://github.com/<user>/BlueCelluLab/actions/runs/8169106907/job/22332500653

## Comment 1 (none)

Logs from the successful run (2nd attempt): https://github.com/<user>/BlueCelluLab/actions/runs/8169106907/job/22334002556

## Comment 2 (member)

Thanks!

## Comment 3 (member)

My read of the trace is that for some reason `bluecellulab-0.0.1.dev1/tests/examples/circuit_sonata_quick_scx_multi_circuit/components/CircuitB/mo` is not marked as a directory in the archive, i.e., the headers don't indicate that it's a directory. Any idea how the source distribution is being built? (Is that path a symlink, or something like that?)

## Comment 4 (none)

Oh I see. Those directories contain static files required to run some tests and those are excluded from the package.

## Comment 5 (none)

With the newer versions of uv and tox-uv, restarting the workflow does not change the outcome. If the cache fails, the whole workflow fails.

I rolled back to uv==0.1.14 and tox-uv==1.4.0

## Comment 6 (none)

Thanks for the quick action, @<user>!

Is there a workaround to prevent this from happening while the new release isn't available? This continues to happen even after rolling back to `uv` 0.5.13.

## Comment 7 (member)

No, but we'll probably release today.

## Comment 8 (none)

Sounds great! Thanks!
