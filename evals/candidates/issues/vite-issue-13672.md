# Non-deterministic build

State: closed. Comments shown: 8 of 42.

## Body

### Describe the bug

Executing builds multiple times with the same code generates different hashes.

### Reproduction

https://github.com/<user>/vite-non-deterministic-build-repro

### Steps to reproduce

Clone the aforementioned repro, install dependencies, and execute `npm run build` multiple times. Verify the hash of the vendor file.

### System Info

```shell
System:                                                    
    OS: Windows 10 10.0.19045                                
    CPU: (8) x64 Intel(R) Core(TM) i7-10510U CPU @ 1.80GHz   
    Memory: 3.92 GB / 15.76 GB                               
  Binaries:
    Node: 14.21.0
    npm: 9.6.7
  Browsers:
    Edge: Spartan (44.19041.1266.0), Chromium (114.0.1823.58)
    Internet Explorer: 11.0.19041.1566
  npmPackages:
    @vitejs/plugin-legacy: ^4.0.0 => 4.0.1 
    @vitejs/plugin-vue2: ^2.2.0 => 2.2.0 
    @vitejs/plugin-vue2-jsx: ^1.1.0 => 1.1.0 
    vite: ^4.3.8 => 4.3.8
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

## Comment 1 (none)

I'm aware of two similar issues. One is #11911, but it is unrelated to this issue. The other one #13071 might be relevant, but even after commenting on it 10 days ago, I haven't received any response. Therefore, I have created a new issue and provided a reproducible repository.

## Comment 2 (none)

I have written a plugin that prints all the parameters in the transform hook. During two consecutive builds, although the order of their outputs is different, I found that there is only one instance where the content of the output differs after adjusting the order.

```js
plugins: [
    function() {
      return {
        name: 'test',
        transform: (...args) => {
          console.log(args)
        }
      }
    }()
]
```

I have removed a significant amount of irrelevant code, so the hash of the artifact is different from the one in the repro.

First build:

```js
[
  'export { __moduleExports as default } from "C:/Users/<user>/Projects/My/vite-non-deterministic-build-repro/node_modules/dayjs/dayjs.min.js";',
  '\x00C:/Users/<user>/Projects/My/vite-non-deterministic-build-repro/node_modules/dayjs/dayjs.min.js?commonjs-proxy'
]

dist/assets/index-e2988d1d.js    1.10 kB │ gzip:  0.63 kB
dist/assets/vendor-3bedaa96.js  81.22 kB │ gzip: 32.73 kB
✓ built in 1.97s
```

Second build:

```js
[
  'import { getDefaultExportFromCjs } from "\x00commonjsHelpers.js";\n' +
    'import { __require as requireDayjs_min } from "C:/Users/<user>/Projects/My/vite-non-deterministic-build-repro/node_modules/dayjs/dayjs.min.js";\n' +
    'var dayjs_minExports = requireDayjs_min();\n' +
    'export { dayjs_minExports as __moduleExports };export default /*@__PURE__*/getDefaultExportFromCjs(dayjs_minExports);',
  '\x00C:/Users/<user>/Projects/My/vite-non-deterministic-build-repro/node_modules/day
[... cut ...]

## Comment 3 (none)

Facing the same issue! waiting for a fix.

## Comment 4 (none)

I'm seeing this issue as well.

## Comment 5 (none)

The workaround mentioned in #10506, setting [`maxParallelFileOps: 1`](https://github.com/vitejs/vite/issues/10506#issuecomment-1367718113), has seemed to resolve this for me.

## Comment 6 (none)

Has this question been updated? I am currently encountering the same problem, but there is no problem when I create a new project. I don’t know what triggers this hash and why it changes every time I build it ，even if i do not change anything.

## Comment 7 (none)

Any of the solutions provided don't work for me, so I found another solution and it was to provide my own hash.

But first is important to say that my solution may be dangerous  in case that for some reason some different code is injected in the different builds (somebody commented that some Sentry tool was injecting different parameters into the code). 

In order to verify that builds are equal across different builds and environments I recommend to force Rollup to build the code without hashes using the following configuration:

```
build: {
        rollupOptions: {
            output: {
                entryFileNames: 'assets/[name].js',
                chunkFileNames: 'assets/[name].js',
                assetFileNames: 'assets/[name].[ext]',
            }
        }
}
```

and the verify that CRC sums of files doesn't change across builds and environments (You can use `ls -A1 | xargs shasum` in order to display CRC hashes).

If the CRC matches then It's safe to use my workaround.

Workaround:

```JS
import { defineConfig } from 'vite';
import fs from 'fs';

let dynamicHash = null;

const generateConsistentHash = (chunk, ext = '[ext]') => {
    if (dynamicHash === null) {
        if (fs.existsSync('REVISION')) {
            dynamicHash = fs.readFileSync('REVISION').toString();
        }

        // Keep 'base64url' because it will remove '+', '/' and '='
        dynamicHash = dynamicHash ? Buffer.from(dynamicHash, 'hex').toString('base64url') : false;
    }

    return dyna
[... cut ...]

## Comment 8 (member)

Vite 6 now uses `@rollup/plugin-commonjs` v28 which sets `strictRequires: true` by default. Also the legacy plugin issue mentioned in https://github.com/vitejs/vite/issues/13672#issuecomment-1784594387 has been fixed by https://github.com/vitejs/vite/pull/16566.

Closing as the OP case has been fixed.
Feel free to create a new issue if you are still facing this issue. But note that this can be caused by other plugins or frameworks on top of Vite (e.g. https://github.com/vitejs/vite/issues/13672#issuecomment-1784407430, https://github.com/vitejs/vite/issues/13672#issuecomment-2036087018), so please first try with removing the plugins or reporting to the framework side.
