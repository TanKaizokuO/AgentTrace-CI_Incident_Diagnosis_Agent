# nonce tag in __vitePreload (CSP)

State: closed. Comments shown: 8 of 24.

## Body

### Description

I am trying to migrate or default tooling from Webpack to Vite.

The main issue is `nonce`  security police.

Actually, we handle it using `__webpack_nonce__` 

https://webpack.js.org/guides/csp/

I can't interact with the preload function to change it.

https://github.com/vitejs/vite/blob/05712323b292492e9161a6ff7b20bfce43097dfb/packages/vite/src/node/plugins/importAnalysisBuild.ts#L58-L103

I'm already injecting the preload tags manually, JavaScript and CSS files.



### Suggested solution

A way to inject nonce value simular to webpack.

### Alternative

_No response_

### Additional context

## Example Application

https://github.com/<user>/text/blob/48b21b6e524c4aef78a1046e1f19a2bbd85837c4/src/main.js#L3-L4

## Nextcloud apps

Nextcloud is modular, and allow the users to install a variety of apps.
These apps can inject scripts in many parts of nextcloud.

For secure reasons, we use CSP to prevent malicious script injections.

```http
Content-Security-Policy: default-src 'none';base-uri 'none';manifest-src 'self';script-src 'nonce-cHQ...bz0=';style-src 'self' 'unsafe-inline';img-src 'self' data: blob:;font-src 'self' data:;connect-src 'self';media-src 'self';frame-src 'self';frame-ancestors 'self';form-action 'self'
```


### Validations

- [X] Follow our [Code of Conduct](https://github.com/vitejs/vite/blob/main/CODE_OF_CONDUCT.md)
- [X] Read the [Contributing Guidelines](https://github.com/vitejs/vite/blob/main/CONTRIBUTING.md).
- [X] Read the [docs](https://vitejs.dev/guide).
- [X] Check that there isn't already an issue that request the same feature to avoid creating a duplicate.

## Comment 1 (none)

discussion related: https://github.com/vitejs/vite/discussions/5218

## Comment 2 (none)

I have this problem also

## Comment 3 (none)

We're also facing this issue, coming from CRA/webpack. It would be awesome to have CSP nonce support in vite.

## Comment 4 (none)

We are also facing this problem. ATM it makes verifying a CSP is correct very hard. We are forced to set unsafe-inline during development.

## Comment 5 (none)

I'm just now running into this as well.  I converted our apps to Vite a few months ago and I love using it, it's SO FAST.  

I've done a little googling trying to figure out if there is a plugin that will do this and I haven't found anything.  

Do we have any updates on this issue?

## Comment 6 (none)

> > > The script only injects the nonce into what’s in the html. Emotion injects styles using js which is not yet supported in Vite. For now I’m using unsafe-inline for styles.
> > 
> > 
> > Finally i found a way to inject nonce value for emotion.js,thanks for your reply anyway.
> 
> Mind sharing what you did @<user> ? Facing a similar problem with a different library and curious how you solved it.

I mainly face the issue with emotion.js and react/fontawesome,the emotion.js can deal with the solution @<user> offer,use cahce to inject nonce value to inline script/style.

About react/fontawesome,check [https://fontawesome.com/docs/web/dig-deeper/security](url)

use 
```jsx
import { config } from '@fortawesome/fontawesome-svg-core';

// Make sure this is before any other `fontawesome` API calls
config.autoAddCss = false
```

disable the auto add,then import the style from node_module instead,

but the above solution only work for prod,so i change CSP rule by env variable,

dev still using unsafe-inline,and prod mode change to fixed nonce value.

i am also keeping my eyes on the feature @<user> metiond,still hope vite give us a way to cover both dev/prod for this.

## Comment 7 (contributor)

Not sure what backend you all are using, but I ended up working around the issue last night.

1) Added meta tag with the csp-nonce property for the server to inject the real nonce when serving the .html file.
2) Manually chunked the offending js module (to minimize the size of the file that needs to be modified).
3) When the backend serves the offensive file (small chunked module), it uses regex to modify a line of code that sets the nonce to the meta tag's nonce, instead of the usual nonce source (in the case of emotion, the emotion cache).

While this required me doing some work to my backend server, it saved me from having to customize Vite. An alternative would be to manually edit the build after completion, but I opted for the on the fly modification to avoid the manual step.

see: https://github.com/<user>/legocerthub-backend/commit/f12774907997f4dd47daedb6fd8688c7ec4fa73c
and: https://github.com/<user>/legocerthub-frontend/commit/7ea6ec17f537bd22b5c1b0439b7c6243e9c705fa

## Comment 8 (none)

I think I found a workaround without passing the nonce to vite directly. By adding the property 'script-dynamic' (https://content-security-policy.com/strict-dynamic/) to the script-src properties, everythings seems to work fine and I could remove the 'unsafe-inline' property.

Here is a short summary of my setup:

1. Add a nonce plugin like the ones posted by other contributors in this thread.
```ts
const noncePlugin = (placeholderName = 'nonce_by_nginx'): PluginOption => ({
  name: 'add-nonce-script-attr',
  enforce: 'post',
  transformIndexHtml(html) {
    return html
      .replace(new RegExp('<script', 'g'), `<script nonce="${placeholderName}"`)
      .replace(new RegExp('<link', 'g'), `<link nonce="${placeholderName}"`)
  }
})

```
2.Replace the "nonce_by_nginx"-placeholder with a nonce on the server. I used the nginx_substituion_module for this.
```txt
subs_filter nonce_by_nginx $request_id;
```

3. Add the nonce and script-dynamic to the script-src part of the csp header:
```
script-src  'self' 'nonce-$request_id' 'strict-dynamic'
```

Hope this helps :)
