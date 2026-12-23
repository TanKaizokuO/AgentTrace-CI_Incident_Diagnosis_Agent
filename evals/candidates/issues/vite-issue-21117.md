# Server Proxy Urls Don't Respect changeOrigin Setting in Vite Config in Version 7.2.2

State: closed. Comments shown: 8 of 31.

## Body

### Describe the bug

After upgrading to 7.2.2 the redirect from our IDP no longer works. I'm getting a 404 after a POST request is made  to https://localhost:8080

<img width="937" height="281" alt="Image" src="https://github.com/<user>/assets/624120be-5e3a-4408-aa7b-e7f0741a932e" />

I can't provide a reproduction as it requires authenticating against an IDP. 

Currently using 7.1.12. Switching to any 7.2 version results in this issue. 



### Reproduction

https://idonthaveone.com

### Steps to reproduce

_No response_

### System Info

```shell
System:
    OS: macOS 26.1
    CPU: (14) arm64 Apple M3 Max
    Memory: 1.20 GB / 36.00 GB
    Shell: 5.9 - /bin/zsh
  Binaries:
    Node: 22.17.0 - ~/.nvm/versions/node/v22.17.0/bin/node
    Yarn: 4.10.3 - ~/.nvm/versions/node/v22.17.0/bin/yarn
    npm: 10.9.2 - ~/.nvm/versions/node/v22.17.0/bin/npm
  Browsers:
    Edge: 142.0.3595.65
    Safari: 26.1
  npmPackages:
    @vitejs/plugin-react: 5.1.0 => 5.1.0 
    vite: 7.2.2 => 7.2.2
```

### Used Package Manager

yarn

### Logs

_No response_

### Validations

- [x] Follow our [Code of Conduct](https://github.com/vitejs/vite/blob/main/CODE_OF_CONDUCT.md)
- [x] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md).
- [x] Read the [docs](https://vite.dev/guide).
- [x] Check that there isn't [already an issue](https://github.com/vitejs/vite/issues) that reports the same bug to avoid creating a duplicate.
- [x] Make sure this is a Vite issue and not a framework-specific issue. For example, if it's a Vue SFC related bug, it should likely be reported to [vuejs/core](https://github.com/<user>/core) instead.
- [x] Check that this is a concrete bug. For Q&A open a [GitHub Discussion](https://github.com/vitejs/vite/discussions) or join our [Discord Chat Server](https://chat.vite.dev/).
- [x] The provided reproduction is a [minimal reproducible example](https://stackoverflow.com/help/minimal-reproducible-example) of the bug.

## Comment 1 (member)

We need more information to solve this on our side (sending a PR from you would be much easier). Would you provide more information?:
- Which commit caused the issue? (you can use `pkg.pr.new` for the prebuilt packages) <img width="849" height="90" alt="Image" src="https://github.com/<user>/assets/da4ece53-aa07-4263-809b-c275c88dfb74" />
- How do you use the IDP with your Vite app? (e.g. `proxy` option, redirect via `location.href =`, reverse proxy in front of Vite server)
- What option / config are you using?
- What IDP are you using?
- What headers are set for the POST request to Vite?
- Are there any proxies between the browser and the Vite server?

## Comment 2 (none)

I debugged the network flow and see the problem, but don't understand why it's happening. The login flow looks like this:

1. In the UI code we call an endpoint on the server to test if the user is logged in:

<img width="798" height="152" alt="Image" src="https://github.com/<user>/assets/9fcf1a0b-ede9-474e-ab75-9a7dfa010cf2" />

2. This call is proxied to our api gateway like so:

<img width="614" height="608" alt="Image" src="https://github.com/<user>/assets/6aa8dc81-38fe-41ce-bc41-1f885ca94997" />

3. When this endpoint indicates the user is not logged in, we redirect to the login page like this:

<img width="926" height="165" alt="Image" src="https://github.com/<user>/assets/8c36406b-468f-4693-9c72-21d2c3504995" />

The login url is: /auth/login, which is also proxied to our api gateway:

<img width="568" height="533" alt="Image" src="https://github.com/<user>/assets/7f392ad2-737c-48f5-a2a3-e8f9bc3f7778" />

We get a response from the api gateway that redirects us to Azure B2C. This presents the user with a login page. 

<img width="822" height="605" alt="Image" src="https://github.com/<user>/assets/f0214c49-20a7-4ecc-8daf-564dc66a1a26" />

The Azure B2C url itself contains another redirect url for our application used to signin once the user successfully logs in. This is all standard B2C behavior (we don't control this).

4. In version 7.1.12, this redirect looks like this:

<img width="1462" height="846" alt="Image" src="https://github.com/<user>/assets/63212519-03e1-48
[... cut ...]

## Comment 3 (member)

I guess it's related to https://github.com/vitejs/vite/pull/20869 (https://github.com/<user>/http-proxy-3/pull/33). Would you try setting `server.https: false`? If that works, then it's probably related to that PR.

## Comment 4 (member)

> Here is an example of the url received in the api gateway when using 7.1.12:

How is that `GET https://localhost:8080/api/app-user/me HTTP 1.1 200 OK` generated? Does it use some headers to construct that value?

## Comment 5 (none)

It's not that straightforward to set server.https: false. The api gateway is not configured to serve over http. All the proxy urls would have to change in addition. Not saying it's not possible, but it would require several changes, including the B2C configuration.

The call to https://localhost:8080/api/app-user/me is simply called in a React hook as part of a route guard. Nothing special.

## Comment 6 (none)

I found the issue in my gateway. It was this:

<img width="852" height="219" alt="Image" src="https://github.com/<user>/assets/c7c49f2f-2543-46c4-baef-4680868083db" />

If I remove this the headers are available. This is odd because if I understand the documentation, the whole point of _ForwardedHeaders_ is to tell dotnet to trust these forwarded headers from proxy servers.

## Comment 7 (none)

I've released a new version (1.23.1) of http-proxy-3 with the fix merged.

## Comment 8 (member)

#21134 & https://github.com/<user>/http-proxy-3/pull/43
