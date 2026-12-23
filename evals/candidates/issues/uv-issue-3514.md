# Add support for retrying connection failures

State: closed. Comments shown: 8 of 50.

## Body

Tested with uv 0.1.41

While looking for workarounds to https://github.com/astral-sh/uv/issues/3512, I experimented with using --no-cache.
In our case, this actually *increased* the failure rate, as we use a local artifactory based pypi mirror which appears rate limited.
Using the same bash script as in the linked issue but with --no-cache added, and with significantly more packages, we began observing instances where the artifactory server would be overwhelmed and UV would fail with `connection reset by peer`.

Under pip, this was also reproducible though it required a larger number of simultaneous processes (~80), but rather that failing outright PIP would retry connection failures. Please add (ideally configurable) support for retrying connection failures when downloading or querying indexes

## Comment 1 (member)

Can you share more information, e.g., a trace with `--verbose` to demonstrate what's failing? In general, we do already retry.

## Comment 2 (none)

This may be an issue with our artifactory server having an artificially low rate limit or something but I'm not entirely sure.
Logs here:
```
Using Python 3.10.12 interpreter at: /usr/bin/python3
Creating virtualenv at: test_venvs/6c38fa92-edb8-4dc3-8c34-6a395504bd9d/
Activate with: source test_venvs/6c38fa92-edb8-4dc3-8c34-6a395504bd9d/bin/activate
Built 6 editables in 1.74s
Resolved 114 packages in 10.33s
error: Failed to download distributions
  Caused by: Failed to fetch wheel: plotly==4.12.0
  Caused by: Failed to extract archive
  Caused by: error decoding response body
  Caused by: request or response body error
  Caused by: error reading a body from connection
  Caused by: Connection reset by peer (os error 104)
```

## Comment 3 (collaborator)

Potentially related to #3456

(worth noting that requests are already retried about 3 times by default)

## Comment 4 (member)

We don't retry on TCP layer e.g. connection reset errors afaik. I think we'll need to add custom middleware to retry these.

If someone could link or summarize the relevant details about what exactly is retried today that'd be really helpful.

## Comment 5 (collaborator)

Fair, I only did a quick look and it seemed it would retry based on [reqwest-retry](https://github.com/<user>/reqwest-middleware/blob/reqwest-retry-v0.5.0/reqwest-retry/src/retryable_strategy.rs#L144), but `is_connect` is likely not what I thought it was and `io::ErrorKind::ConnectionReset` would need to be checked separately.

Relevant uv code is here https://github.com/astral-sh/uv/blob/main/crates/uv-client/src/base_client.rs#L169

## Comment 6 (member)

Do you have more details at which phase and with which index this happens? I simulated some connection errors but could only trigger cases with retries.

## Comment 7 (none)

All the errors were related to running `uv pip compile`, so it was only trying to collect metadata? I don't have any additional output than what I posted.

The index is https://pypi.org/, but the network involves a Palo Alto firewall that will be decrypting and encrypting traffic, and it seems occasionally this will just fail (either kill the connection or send an empty body).

## Comment 8 (none)

> I've seen a regression in this recently, in the last few days, using the latest version of uv,

I think I can confirm. Just opened https://github.com/astral-sh/uv/issues/8144 before I found this issue here.
