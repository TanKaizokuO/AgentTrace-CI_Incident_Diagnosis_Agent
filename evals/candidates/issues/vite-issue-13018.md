# Optimizing dependencies in build mode fails with too many pending modules

State: closed. Comments shown: 4 of 4.

## Body

### Describe the bug

The [`optimizedDepsBuildPlugin`](https://github.com/vitejs/vite/blob/main/packages/vite/src/node/plugins/optimizedDeps.ts#L79) can result in a failed build if there are more than Rollup's `maxParallelFileOps` (default 20) awaiting optimization before the crawl has ended (which actually triggers the optimization). In the log lines below, note the 20 hanging module load operations.

In my case, increasing up the `rollupOptions.maxParallelFileOps` solved the issue.

Without understanding the details, I wonder if the issue is related to [this recent pull request](https://github.com/vitejs/vite/pull/12851) although I didn't use the feature before hand so can't say for certain.

Btw, I'm really bullish on this feature as it resolves a couple issues I was having seeing different behavior between dev and prod builds.


### Reproduction

apologies

### Steps to reproduce

Configure `optimizeDeps.disabled` to false and `commonjsOptions.include` to [] to enable the esbuild based dependency optimization.

Have a handful of top level external dependencies requiring optimization (eg commonjs), and reduce `rollupOptions.maxParallelFileOps` to a number less than the number of dependencies.

### System Info

```shell
vite v4.33
```


### Used Package Manager

yarn

### Logs

error during build:
Error: Unexpected early exit. This happens when Promises returned by plugins cannot resolve. Unfinished hook action(s) on exit:
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/react.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@emotion_react_jsx-runtime.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/bootstrap.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@rails_ujs.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/polished.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@emotion_react.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/rollbar.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/tippy__js.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/focus-trap.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/qs.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@emotion_styled.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/react-map-gl.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/choices__js.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@rails_activestorage.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/focus-trap-react.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/react-dom.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/axios.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/react_ujs.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/react-dom_client.js"
(vite:optimized-deps-build) load "/zygote/node_modules/.vite/deps_build-d123dee8/@rollbar_react.js"
    at EventEmitter.handleEmptyEventLoop (file:///zygote/node_modules/rollup/dist/es/shared/node-entry.js:24884:20)
    at Object.onceWrapper (node:events:627:28)
    at EventEmitter.emit (node:events:513:28)
    at process.<anonymous> (file:///zygote/node_modules/rollup/dist/es/shared/node-entry.js:24878:55)
    at process.emit (node:events:525:35)

pid 1776 exit 1
Build with Vite failed! ❌


### Validations

- [X] Follow our [Code of Conduct](https://github.com/vitejs/vite/blob/main/CODE_OF_CONDUCT.md)
- [X] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md).
- [X] Read the [docs](https://vitejs.dev/guide).
- [X] Check that there isn't [already an issue](https://github.com/vitejs/vite/issues) that reports the same bug to avoid creating a duplicate.
- [X] Make sure this is a Vite issue and not a framework-specific issue. For example, if it's a Vue SFC related bug, it should likely be reported to [vuejs/core](https://github.com/<user>/core) instead.
- [X] Check that this is a concrete bug. For Q&A open a [GitHub Discussion](https://github.com/vitejs/vite/discussions) or join our [Discord Chat Server](https://chat.vitejs.dev/).
- [X] The provided reproduction is a [minimal reproducible example](https://stackoverflow.com/help/minimal-reproducible-example) of the bug.

## Comment 1 (member)

I can confirm in a large project too that https://github.com/vitejs/vite/pull/12851 (released in vite 4.3.0-beta.6) seems to make the `rollupOptions.maxParallelFileOps` workaround necessary. (Though the build hangs indefinitely for me without additional logs)

## Comment 2 (member)

> I can confirm in a large project too that #12851 (released in vite 4.3.0-beta.6) seems to make the `rollupOptions.maxParallelFileOps` workaround necessary. (Though the build hangs indefinitely for me without additional logs)

Can you provide a mini-repro, I can't reproduce it :cry:

## Comment 3 (none)

I'm also facing the same issue. The project was on vite `4.2.2` when vite started producing different hashes and build sizes in consecutive builds. Based on this pr(https://github.com/vitejs/vite/pull/12558), vite was upgraded to `4.4.8`. This was when we started getting the error. The current workaround is to set the `rollupOptions.maxParallelFileOps` to 100(arbitrary).

## Comment 4 (none)

This bit me today. Thanks for posting your solve @<user>. @<user>  I also arbitrarily set mine to 100 because im not even supposed to be in this area of my codebase 😂 🗺️
