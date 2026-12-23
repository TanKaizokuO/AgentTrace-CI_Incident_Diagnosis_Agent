# uv version 0.11.x appears to be broken for macos

State: closed. Comments shown: 8 of 44.

## Body

### Summary

I am running on a 2021 M1 macbook pro with Sequoia 15.7.4.

For background, I recently was testing a uv-based build to use in an air-gapped context, and to do a quick-and-dirty test on my mac, I installed a fresh version of uv. I did so using the script-based workflow and the `UV_INSTALL_DIR=<dir>` flag/var. It was at this point that uv appeared to be fully broken. Every command seemed to generate errors of the flavor:

```shell
thread 'main2' (1920128) panicked at crates/uv-client/src/base_client.rs:581:14:
Failed to build HTTP client.: reqwest::Error { kind: Builder, source: InvalidCertificate(Other(OtherError(UnsupportedCriticalExtension))) }
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace

thread 'main' (1920127) panicked at crates/uv/src/lib.rs:2788:10:
Tokio executor failed, was there a panic?: Any { .. }
```

I ended up spending the better part of a day debugging, doing such things as:

- Furiously combing the uv docs
- Explicitly providing `--system-certs` and setting `SSL_CERT_{DIR,FILE}` (I'm behind a company network on vpn, unproxied)
- Trying the other VPN that is proxied, with systems env variables set.
- Disconnecting from company network.
- Switching to the PyPi index from our internal index, while on the company network.
- Reinstalling rust, rustup, python...

In the end, I finally landed on downgrading to uv v0.10.12, and **_voila!_** everything is back to working as expected.

Just to be sure, I reinstalled the latest, v0.11.3, and the errors were back, exactly the same. Downgraded to v0.10, and working again. I also tested all the v0.11.x versions and can confirm they do not work for me.

All this said... I am **_reasonably_** confident this is not a peculiarity to my specific setup, but that's a tricky one to rule out. Much more likely that I'm doing something silly 🙃

Let me know if I can provide further info, and I'll include a minimal-reproducer below

```shell
$ uname -a
Darwin <hostname> 24.6.0 Darwin Kernel Version 24.6.0: [...]
$ sw_vers
ProductName:    macOS
ProductVersion:   15.7.4
BuildVersion:   24G517
$ uv --version
uv 0.10.12 (00d72dac7 2026-03-19 aarch64-apple-darwin)
$ uv cache clean
Clearing cache at: <HOME>/.cache/uv
Removed 269 files (7.3MiB)

$ mkdir uv-test-0.10 && cd uv-test-0.10
$ uv init
Initialized project `uv-test-0-10`
$ uv add requests
Using CPython 3.14.3 interpreter at: <PATH>/bin/python3.14
Creating virtual environment at: .venv
Resolved 6 packages in 567ms
Prepared 5 packages in 204ms
Installed 5 packages in 16ms
 + certifi==2026.2.25
 + charset-normalizer==3.4.7
 + idna==3.11
 + requests==2.33.1
 + urllib3==2.6.3

 $ cd ..
 $ curl -LsSf https://astral.sh/uv/install.sh | sh
downloading uv 0.11.3 aarch64-apple-darwin
installing to <HOME>/.local/bin
  uv
  uvx
everything's installed!
$ uv cache clean
Clearing cache at: <HOME>/.cache/uv
Removed 137 files (3.6MiB)

$ mkdir uv-test-0.11 && cd uv-test-0.11
$ uv init

thread 'main2' (1958661) panicked at crates/uv-client/src/base_client.rs:581:14:
Failed to build HTTP client.: reqwest::Error { kind: Builder, source: InvalidCertificate(Other(OtherError(UnsupportedCriticalExtension))) }
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace

thread 'main' (1958660) panicked at crates/uv/src/lib.rs:2788:10:
Tokio executor failed, was there a panic?: Any { .. }

$ curl -LsSf https://astral.sh/uv/0.10.12/install.sh | sh
downloading uv 0.10.12 aarch64-apple-darwin
no checksums to verify
installing to <HOME>/.local/bin
  uv
  uvx
everything's installed!
$ uv init
Initialized project `uv-test-0-11`
$ uv add requests
Using CPython 3.14.3 interpreter at: <PATH>/bin/python3.14
Creating virtual environment at: .venv
Resolved 6 packages in 443ms
Prepared 5 packages in 168ms
Installed 5 packages in 25ms
 + certifi==2026.2.25
 + charset-normalizer==3.4.7
 + idna==3.11
 + requests==2.33.1
 + urllib3==2.6.3
```


### Platform

MacOS 15.7.4, arm64 (M1 Max)

### Version

uv 0.11.x

### Python version

Python 3.14.3

## Comment 1 (member)

I develop on macOS and have not encountered this, so I'm worried this is actually specific to your setup. I'll look into it though.

## Comment 2 (member)

Was `SSL_CERT_*` definitely unset during your reproduction?

## Comment 3 (member)

Do you know what kind of certificate your organization is using?

## Comment 4 (contributor)

I tested uv 0.11.3 on macOS 26.2 (arm64) and couldn't reproduce the certificate error. All operations worked normally.

Since you mentioned being on a company network, this looks like it might be related to corporate certificate handling. A few questions:

1. **Do you have custom root certificates installed?** The `UnsupportedCriticalExtension` error suggests a certificate with an X.509 extension that the TLS library doesn't recognize. You can check with:
   ```bash
   security dump-trust-settings
   ```

2. **Does this happen outside your corporate network?** You mentioned trying disconnected from VPN, but were you still on corporate WiFi/network?

3. **Can you test on a fresh macOS user account?** This would help rule out user-specific certificate store issues.

4. **What's in your system certificate store?** Run:
   ```bash
   ls -la /etc/ssl/certs/ 2>/dev/null || echo "No custom certs"
   ```

The fact that 0.10.12 works suggests something changed in TLS/certificate handling between versions. If you can provide more details about your certificate setup, that would help identify what specific certificate or extension is causing the issue.

## Comment 5 (none)

> Was `SSL_CERT_*` definitely unset during your reproduction?

Well, heck... This is 100% the case.

So the behavior that appears to have changed is that uv v0.11 finds the cert file from the environment, even without `system-certs = true`.

```shell
$ curl -LsSf https://astral.sh/uv/install.sh | sh
downloading uv 0.11.3 aarch64-apple-darwin
installing to /Users/<user>/.local/bin
  uv
  uvx
everything's installed!
$ env | grep -i ssl
SSL_CERT_FILE=<PATH>/tls-ca-bundle.pem
$ unset SSL_CERT_FILE
$ env | grep -i ssl

$ mkdir uv-test-0.11 && cd uv-test-0.11
$ uv init
Initialized project `uv-test-0-11`
```

@<user>

## Comment 6 (none)

for me that won't be possible. this crt file is centralized for all our machines, we cannot ask to build/edit it...

## Comment 7 (none)

Oh, does that means in our custom crt file there is own invalid certificate that made uv crash ?

I mean, crt usually works pretty fine, but it may be possible our dear sysadmins just let old certificates expire without cleaning them....

## Comment 8 (member)

> Oh, does that means in our custom crt file there is own invalid certificate that made uv crash ?

Not exactly -- your certificate bundle might have certificates that are valid, just not for the purposes of web traffic. When that happened, uv would hard reject the entire bundle rather than silently ignoring those certs (which is safe to do, since the failure state would be a lack of a chain construction).
