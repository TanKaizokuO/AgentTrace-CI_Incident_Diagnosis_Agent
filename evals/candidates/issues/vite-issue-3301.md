# HMR breaks when modifying React context provider

State: closed. Comments shown: 8 of 51.

## Body

<!-- 中文用户请注意：请仔细阅读以下模版，如果不遵循模版，issue 将会被直接关闭。 -->
<!--
  !!! IMPORTANT !!!
  Please do not ignore this template. If you do, your issue will be closed immediately.
-->

### Describe the bug

<!-- A clear and concise description of what the bug is. -->

<!-- If you intend to submit a PR for this issue, tell us in the description. Thanks! -->

Vite HMR breaks when modifying React context provider
Related: https://github.com/vitejs/vite-plugin-react/issues/24

### Reproduction

<!--
  Please provide a link to a repo that can reproduce the problem you ran into.

  A reproduction is required unless you are absolutely sure that the issue is obvious and the provided information is enough to understand the problem. If a report is vague (e.g. just a generic error message) and has no reproduction, it will receive a "need reproduction" label. If no reproduction is provided after 3 days, it will be auto-closed.
-->

[<user>/vite-react-usecontext](https://github.com/<user>/vite-react-usecontext "<user>/vite-react-usecontext")

### System Info

Output of `npx envinfo --system --npmPackages vite,@vitejs/plugin-vue --binaries --browsers`:

```node
  System:
    OS: macOS 10.15.7
    CPU: (8) x64 Intel(R) Core(TM) i7-4870HQ CPU @ 2.50GHz
    Memory: 413.26 MB / 16.00 GB
    Shell: 5.7.1 - /bin/zsh
  Binaries:
    Node: 15.14.0 - ~/.nvm/versions/node/v15.14.0/bin/node
    Yarn: 1.22.10 - /usr/local/bin/yarn
    npm: 7.7.6 - ~/.nvm/versions/node/v15.14.0/bin/npm
    Watchman: 4.9.0 - /usr/local/bin/watchman
  Browsers:
    Brave Browser: 89.1.21.76
    Chrome: 90.0.4430.93
    Firefox: 87.0
    Firefox Developer Edition: 89.0
    Safari: 14.0.3
  npmPackages:
    vite: ^2.2.3 => 2.2.4 
```

Used package manager: npm

### Logs <!-- (Optional if provided reproduction) -->

<!--
  Please try not to insert an image but copy paste the log text.

  1. Run `vite` or `vite build` with the `--debug` flag.
  2. Provide the error log here.
     `node` is used as highlight to improve some colors in stack-traces.
     If it doesn't work quite well, try `console`.
-->

---

### Before submitting the issue, please make sure you do the following

- [x] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/.github/contributing.md).
- [x] Read the [docs](https://vitejs.dev/guide).
- [x] Check that there isn't already an issue that reports the same bug to avoid creating a duplicate.
- [x] Provide a description in this issue that describes the bug.
- [x] Make sure this is a Vite issue and not a framework-specific issue. For example, if it's a Vue SFC related bug, it should likely be reported to https://github.com/<user>/vue-next instead.
- [x] Check that this is a concrete bug. For Q&A open a [GitHub Discussion](https://github.com/vitejs/vite/discussions) or join our [Discord Chat Server](https://chat.vitejs.dev/).

## Comment 1 (none)

In my case the context mechanism behind react seems to break - I get 2 renders of the same component:
- 1 with the default react context value (even though provider is specified)
- 1 with the value from the provider

My config for vite is empty so no other plugins can be influencing this. The only thing that helps is restarting vite (simple reload of the website does not work so it must be caching of HMR even on reloads). Disabling HMR entirely `server.hmr = false` fixes the issue at the cost of no HMR.

After changing more things afterwards I suddenly started getting a weird `_s is not defined` in the component even with the most barebones context when HMR kicks in after changing anything. (again fixed by restarting vite).

```
App.tsx:25 Uncaught TypeError: _s is not a function
    at App (App.tsx:25)
    at renderWithHooks (react-dom.development.js:14985)
    at mountIndeterminateComponent (react-dom.development.js:17811)
    at beginWork (react-dom.development.js:19049)
    at HTMLUnknownElement.callCallback2 (react-dom.development.js:3945)
    at Object.invokeGuardedCallbackDev (react-dom.development.js:3994)
    at invokeGuardedCallback (react-dom.development.js:4056)
    at beginWork$1 (react-dom.development.js:23964)
    at performUnitOfWork (react-dom.development.js:22776)
    at workLoopSync (react-dom.development.js:22707)
```

<details>
<summary>Debug trace from Vite</summary>
<pre>
$ vite --debug
  vite:config TS + native esm config loaded in 27ms URL {
  href: '
[... cut ...]

## Comment 2 (none)

I am also facing the same issue and indeed it's related to Vite or [@vitejs/plugin-react](https://github.com/vitejs/vite/tree/main/packages/plugin-react#readme). I have tried to run the same application using the react-scripts package (used by create-react-app) and I was able to preserve the state even after modifying the context provider. 

Wondering if it's because Vite HMR triggers component reload (resetting any previous state) on modifying initial state values:
```js

// CounterContext.jsx
const CounterContext = createContext({
  counter: 0,
  setCounter: (value) => { console.log('this is default value') }
})
/* CouterProvider ... */


// MyComponent.jsx
const MyComponent = (props) => {
  const { counter, setCounter } = useContext(CounterContext);
  /* Render logic ... */
}
```
 When CounterContext.jsx is modified, the counter and setCounter inside MyComponent.jsx are assigned the default context values and you can see it printing "this is default value" on calling setCounter.

## Comment 3 (none)

@<user> Is there a solution to this problem?

## Comment 4 (none)

While attempting to migrate an app that uses context quite a bit, this has blocked me from moving forward as well. It would be great to get an update on whether or not this is going to be worked on. It seems to happen when the createContext hook is in the same file as the component where the Provider is used. In my case, I don't have a clean way to insert it on a parent component without wrapping my entire app where the routes are, which is not something I wish to do. I found [a related issue in Snowpack,](https://github.com/<user>/snowpack/discussions/1555) which also uses `esbuild` to do HMR.

## Comment 5 (none)

> I am also facing the same issue and indeed it's related to Vite or [@vitejs/plugin-react](https://github.com/vitejs/vite/tree/main/packages/plugin-react#readme). I have tried to run the same application using the react-scripts package (used by create-react-app) and I was able to preserve the state even after modifying the context provider.
> 
> Wondering if it's because Vite HMR triggers component reload (resetting any previous state) on modifying initial state values:
> 
> ```js
> // CounterContext.jsx
> const CounterContext = createContext({
>   counter: 0,
>   setCounter: (value) => { console.log('this is default value') }
> })
> /* CouterProvider ... */
> 
> 
> // MyComponent.jsx
> const MyComponent = (props) => {
>   const { counter, setCounter } = useContext(CounterContext);
>   /* Render logic ... */
> }
> ```
> 
> When CounterContext.jsx is modified, the counter and setCounter inside MyComponent.jsx are assigned the default context values and you can see it printing "this is default value" on calling setCounter.

Having the same issue.

## Comment 6 (none)

It's still a strong reason to choose nextjs instead of vitejs just because of context losing, in real app, a context losing will easily cause a tab 100% CPU because of an error loop, have to keep a task manager open and kill the tab.

## Comment 7 (none)

Not sure why people are thumbs downing @<user> - I'm working on a very large app where these HMR issues are leading to all kinds of unpredictable issues. In some cases this does lead to having to kill the tab, in some cases it leads to unexpected app behaviors, and in some cases an Auth0 redirect loop (which is so hard to debug that I'm not even 100% sure it's related to this issue). It really is a massive headache for me and my team, though the size of the app means that disabling fastRefresh is also not a great solution.

## Comment 8 (contributor)

I've pushed up a PR that fixes this issue, according to a test I wrote based off the reproduction in the issue description.  But, it requires a change to how Vite handles `import.meta.hot.invalidate()`, so I think it will need some discussion with the Vite team.
