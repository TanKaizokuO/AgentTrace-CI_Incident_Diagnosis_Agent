# Flaky tests when using Vite with Playwright

State: closed. Comments shown: 1 of 1.

## Body

### Describe the bug

When running Playwright tests in our React-Vite application the tests are flaky. The error that arises can be seen here:
![image](https://user-images.githubusercontent.com/109527367/232445252-5a28be9d-ea03-4bb8-beed-4ef6ee8fee13.png)


This flakiness only arises in a React-Vite application and does not happen when running the project using CRA. We think the problem is related to the Vite server throwing errors that are not caught. For now we run our e2e tests using [local-web-server](https://www.npmjs.com/package/local-web-server) like this in our playwright.config.ts:

```ts
  webServer:
      {
        command: `npx local-web-server -p 5173 --spa index.html --spa.asset-test-fs -d dist`,
        url: 'http://127.0.0.1:5173',
        timeout: 30 * 1000,
      },

```

The error seems to happen more often in Firefox but it happens in other browsers as well (Safari, Webkit and Chromium). It also occurs both on MacOs devices and Windows devices.

### Reproduction

https://github.com/<user>/playwright-test-vite

### Steps to reproduce

Run the following commands to set up the repository and run the tests:

```bash
npm i
npm run dev
npx playwright test --project firefox --repeat-each 300
```

As the test are flaky, we recommend running this a few times just in case it passes by chance.

### System Info

```shell
System:
    OS: Windows 10 10.0.19045
    CPU: (8) x64 11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz
    Memory: 4.30 GB / 15.69 GB
  Binaries:
    Node: 18.12.1 - ~\AppData\Local\Volta\tools\image\node\18.12.1\node.EXE
    npm: 8.19.2 - ~\AppData\Local\Volta\tools\image\node\18.12.1\npm.CMD
  Browsers:
    Edge: Spartan (44.19041.1266.0), Chromium (112.0.1722.48)
    Internet Explorer: 11.0.19041.1566
  npmPackages:
    @vitejs/plugin-react-swc: ^3.0.0 => 3.3.0
    vite: ^4.2.0 => 4.2.1
```


### Used Package Manager

npm

### Logs

_No response_

### Validations

- [X] Follow our [Code of Conduct](https://github.com/vitejs/vite/blob/main/CODE_OF_CONDUCT.md)
- [X] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md).
- [X] Read the [docs](https://vitejs.dev/guide).
- [X] Check that there isn't [already an issue](https://github.com/vitejs/vite/issues) that reports the same bug to avoid creating a duplicate.
- [X] Make sure this is a Vite issue and not a framework-specific issue. For example, if it's a Vue SFC related bug, it should likely be reported to [vuejs/core](https://github.com/<user>/core) instead.
- [X] Check that this is a concrete bug. For Q&A open a [GitHub Discussion](https://github.com/vitejs/vite/discussions) or join our [Discord Chat Server](https://chat.vitejs.dev/).
- [X] The provided reproduction is a [minimal reproducible example](https://stackoverflow.com/help/minimal-reproducible-example) of the bug.

## Comment 1 (member)

Vite's preview server is async, and can take some time to startup depending on the plugins used. You need to make sure in your tests that the preview server is fully started up before testing the page. e.g. https://www.npmjs.com/package/wait-on
