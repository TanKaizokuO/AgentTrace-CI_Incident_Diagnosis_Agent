# Running on root directory "Failed to resolve entry for package"

State: closed. Comments shown: 8 of 33.

## Body

### Describe the bug

When running on Linux, in the root directory, if you try to access vite_url:3000/path-of-working-dir, you will get the following error:

```
Failed to resolve entry for package "/my-vue-app". The package may have incorrect main/module/exports specified in its package.json: Failed to resolve entry for package "/my-vue-app". The package may have incorrect main/module/exports specified in its package.json.
```

Steps to reproduce:
1. `cd /`
2. `npm create vite@latest my-vue-app -- --template vue`
3. `cd my-vue-app`
4. `npm run dev`
5. Access `http://192.168.64.13:3000/my-vue-app`
6. See error

If `my-vue-app` is on any other folder other than `/` (root directory) this error doesn't happen.

This is running on a Ubuntu VM inside my M1 Pro Macbook.

### Reproduction

Reproduction steps above

### System Info

```shell
System:
    OS: Linux 5.4 Ubuntu 20.04.3 LTS (Focal Fossa)
    CPU: (4) arm64 unknown
    Memory: 1.27 GB / 7.75 GB
    Container: Yes
    Shell: 5.0.17 - /bin/bash
  Binaries:
    Node: 16.13.2 - /usr/bin/node
    Yarn: 1.22.15 - /usr/bin/yarn
    npm: 8.1.2 - /usr/bin/npm
  Browsers:
    Chromium: 98.0.4758.80
  npmPackages:
    @vitejs/plugin-vue: ^2.2.0 => 2.2.0
    vite: ^2.8.0 => 2.8.0
```


### Used Package Manager

npm

### Logs

```shell
Failed to resolve entry for package "/my-vue-app". The package may have incorrect main/module/exports specified in its package.json: Failed to resolve entry for package "/my-vue-app". The package may have incorrect main/module/exports specified in its package.json.
    at packageEntryFailure (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:29511:11)
    at resolvePackageEntry (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:29507:9)
    at tryResolveFile (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:29237:38)
    at tryFsResolve (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:29219:16)
    at Context.resolveId (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:29112:56)
    at Object.resolveId (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:38242:55)
    at processTicksAndRejections (node:internal/process/task_queues:96:5)
    at async ModuleGraph.resolveUrl (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:53426:26)
    at async ModuleGraph.getModuleByUrl (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:53311:23)
    at async doTransform (/my-vue-app/node_modules/vite/dist/node/chunks/dep-c9c9d3e5.js:52879:20
```
```


### Validations

- [X] Follow our [Code of Conduct](https://github.com/vitejs/vite/blob/main/CODE_OF_CONDUCT.md)
- [X] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md).
- [X] Read the [docs](https://vitejs.dev/guide).
- [X] Check that there isn't [already an issue](https://github.com/vitejs/vite/issues) that reports the same bug to avoid creating a duplicate.
- [X] Make sure this is a Vite issue and not a framework-specific issue. For example, if it's a Vue SFC related bug, it should likely be reported to https://github.com/<user>/core instead.
- [X] Check that this is a concrete bug. For Q&A open a [GitHub Discussion](https://github.com/vitejs/vite/discussions) or join our [Discord Chat Server](https://chat.vitejs.dev/).
- [X] The provided reproduction is a [minimal reproducible example](https://stackoverflow.com/help/minimal-reproducible-example) of the bug.

## Comment 1 (none)

I've tested in a container running `node:16-alpine` interactively on a Linux host (5.14) and the bug is reproducible. 

```
$ docker run --rm -it node:16-alpine ash
# npm create vite@latest my-vue-app -- --template vue
# cd /my-vue-app
# yarn
# yarn run dev --host
```
Then on a browser:
-> `http://172.17.0.2:3000/my-vue-app` -> Error 500

## Comment 2 (contributor)

```bash
[vite] Internal server error: Failed to resolve entry for package...
```
Workaround; Entry point  differs from `index.js` in root folder. Add your entrypoint to `package.json` main key:

```json
{
  "main": "[your_entry_point]"
}
```

## Comment 3 (none)

I encounter this issue with vite 2.9+ and it wasn't the case before. Defining an entry point in the “main” field of `package.json` indeed solve the issue.

But since I'm already defining my two entry points in `optimizeDeps.entries` I think it shouldn't be necessary to include them as well in the `package.json`

## Comment 4 (contributor)

Same. Started facing this after 2.9. I was able to reproduce it here - https://stackblitz.com/edit/github-12zodn?file=src%2Fentry-server.js&terminal=dev

For me, It seems to be happening when I use `vite.transformIndexHtml` and pass `<style>` tags to it during SSR 🤔

## Comment 5 (none)

@<user> My issue was indeed caused by `transformIndexHtml` and I was able to fix it in https://github.com/<user>/mon-entreprise/commit/c2014f73f6dd0f688b9b61cf39ce11f9b0556a21

You probably don't have the exact same problem but you can log `req.url` to see what is the request causing this error.

## Comment 6 (none)

Just encountered something that may be very much related to this in SvelteKit (Although it also happens when using vite directly)
When trying to access `localhost:<port>/some/path` if the directory `/some/path` on your disk happens to contain a package.json (Doesn't matter what directory) then you get the error `Failed to resolve entry for package "/home/<user>/Documents". The package may have incorrect main/module/exports specified in its package.json.` (In this case I just put a package.json in my documents folder and tried to access `localhost:5173/home/<user>/Documents`)

It doesn't matter which directory it is, could be totally unrelated to the directory vite was started in. This probably shouldn't happen.

## Comment 7 (none)

> 

have you resolved this? i had the same issue with `primevue/menuitem`

## Comment 8 (none)

Hey, I've had this issue with `primevue/menuitem` and some other exports. The thing with the [`primevue/menuitem` package](https://github.com/<user>/primevue/blob/master/components/lib/menuitem/package.json) is that it contains only types. If you do `import { MenuItem } from 'primevue/menuitem'`, vite will try to import code from the package and fail to do so.

This is also cause by the way imports works in typescript, and more precisely import of types. Theses three following imports tell typescript to do different things, and only the last one is the good one in our case:
```typescript
// try to import the symbol MenuItem of the package, fails here because there is no code
import { MenuItem } from 'primevue/menuitem';
// translated to the following javascript
import { MenuItem } from 'primevue/menuitem';

// does not try to import the MenuItem symbol, but still try to import the package, in case the package does some side effects
// and so fails, because there is still no code
import { type MenuItem } from 'primevue/menuitem';
// translated to the following javascript
import {} from 'primevue/menuitem';

// does not try to import the MenuItem symbol nor the package
import { type MenuItem } from 'primevue/menuitem';
// translated to no javascript at all, the whole import is eluded, and vite is happy
```

I had the error personally because we used the typescript-eslint rule [consistent-type-imports](https://typescript-eslint.io/rules/consistent-type-imports/) with the fix sty
[... cut ...]
