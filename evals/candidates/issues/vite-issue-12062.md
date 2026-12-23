# Vite crash when switching between two significantly different branches - RangeError: Set maximum size exceeded

State: closed. Comments shown: 8 of 28.

## Body

### Describe the bug

In our case, by running vite in local dev and switching between our release branches with `git checkout` then we see the shell/vite crash and the browser die.  It seems like HMR is not able to keep up with so many files changing so quickly.

#### Examination of the stack trace

It seems like since so many files change at the same time, it triggers this event handler many times:
https://github.com/vitejs/vite/blob/8c87af7c03f5b989c8c86cf0c4efb0313c24af82/packages/vite/src/node/server/index.ts#L506-L511

The event handler is calling `handleFileAddUnlink`:
https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L195

Which subsequently calls `updateModules`:
https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L204

Calls `propagateUpdate` at this line over-and-over again (10+ times according to stack trace):
https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L313

Then calls `propagateUpdate` one more time before hitting the `RangeError`:
https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L148

Finally, the exception/crash is triggered at this point:
https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L246

### Reproduction

not yet...

### Steps to reproduce

1. Checkout branch "A" 
2. Run yarn vite
3. Checkout branch "B" that is significantly different than "A"
4. Watch in the terminal and browser for the crash

### System Info

```shell
Vite 4.1.1
```


### Used Package Manager

yarn

### Logs

```
boundaries.add({                                                                                                                                                                      
^

RangeError: Set maximum size exceeded
at Set.add (<anonymous>)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38291:20)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (file:///xxx/node_modules/vite/dist/node/chunks/dep-3007b26d.js:38347:13)
at propagateUpdate (fil
[... cut ...]

## Comment 1 (contributor)

So weird that we exceed `16777216` entries in the set, maybe there is a bug in invalidating set entries 🤔

## Comment 2 (contributor)

actually yeah, @<user> isn't this a bug? 

https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L144-L147

https://github.com/vitejs/vite/blob/167753d3754507430600a1bc2b100ca321b17a86/packages/vite/src/node/server/hmr.ts#L246-L249

Set are not smart enough to deduplicate objects based on their property, for this to work as intended, the entries we want deduplicated would have to reference the same variable

https://www.typescriptlang.org/play#code/JYOwLgpgTgZghgYwgAgEIHsCuIAmcoCeyA3gFDIXIBGWu+BAXMgM5hSgDmA3OZYkgAdIOAGrA4TVuxDdSAX1KkE6EK2QBbAgGUIYZAF5kICAHdkOsAB4M2PIQB8ACgCUPUposA6ODhyOylNS0dozIAOQAjGEANLwU-BBCEKLiTGEANnCZ2XBh8q7u2rrevv5xQbb0aVGxgQlJKRLhOTl5cgVKKszo6RCe6egcjh66rkA

## Comment 3 (member)

By digging down the history, it seems this `Set` is intended to be used to dedupe the `boundaries` variable.
https://github.com/vitejs/vite/commit/0974dbeb7f4de03ff7c6091ca1a507470a0f6977#diff-54add59d921f03d4386f04ed8726faa5634abb4898f3e5a14f2c641431475781

I think it's a bug. It needs to be something like:
```ts
const boundaries = new Map<ModuleNode, Set<ModuleNode>>()
const s = boundaries.get(boundary) ?? new Set()
s.add(acceptedVia)
boundaries.set(boundary, s)
```

## Comment 4 (contributor)

removed
(follow along with what Ben has, he's more onto the trail)..

## Comment 5 (contributor)

> @<user> I am testing what you suggested below. Now when switching between branches I get the error below. `SomeFile.tsx` exists in the first branch but does not exist in the branch I'm switching to. I don't have a ton of time to dig into this so if someone feels inspired to take a look, feel free.

Hi @<user> I made a pr #12125  that uses a hash to compare duplicated modules. Let me know if that fixes it

## Comment 6 (contributor)

would [this plugin](https://github.com/<user>/vite-plugin-entry-shaking) help with the barrel export issue?

## Comment 7 (member)

This sounds a lot of additional tooling just to avoid writing explicit import in the first place. And most people often combine barrels export with `export *`
But maybe this is worth it for the UI lib in monorepos

## Comment 8 (member)

Closing this issue as I guess it's fixed. There's two reports that confirmed #12658 fixed their issues (https://github.com/vitejs/vite/pull/12658#issuecomment-1489631731, https://github.com/vitejs/vite/issues/12087#issuecomment-1502249690).
