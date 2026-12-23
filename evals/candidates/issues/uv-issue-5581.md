# shared env: executables perms problem on install

State: closed. Comments shown: 8 of 48.

## Body

As a follow up to https://github.com/astral-sh/uv/issues/5496 - there is another (new?) perms issue.

There are 2 possibly related issues

1. I have upgraded to 0.2.31

```
$ uv pip install py-spy
Resolved 1 package in 1m 33s
error: Failed to install: py_spy-0.3.14-py2.py3-none-manylinux_2_5_x86_64.manylinux1_x86_64.http.whl (py-spy==0.3.14)
  Caused by: failed to set permissions for file `/env/lib/conda/stas-inference/bin/py-spy`
  Caused by: Operation not permitted (os error 1)
```
and the file has the correct perms, but is owned by another user in the cache and I think it copied the file from the cache:
```
-rwxrwxrwx 2 foo foo 9.4M Jul 17 05:13 /env/lib/conda/stas-inference/bin/py-spy
```

Not sure if it copies it from this file?
```
-rwxrwxrwx 3 foo foo 9.4M Jul 17 05:13 /env/cache/uv/archive-v0/KXNvF2h2RHusTTHhLSDxY/py_spy-0.3.14.data/scripts/py-spy
*
```

So that `0666` in this case has to be `0777` perhaps for executable files here https://github.com/astral-sh/uv/pull/5498

So currently nobody can use `uv` on our setup because of that.

2. another user reported a similar issue:

```
error: Failed to install: deepspeed-0.14.4-py3-none-any.whl (deepspeed==0.14.4)
  Caused by: failed to hardlink file from /data/env/cache/uv/archive-v0/v9yFzmI6xnIw5rZHZhlUq/deepspeed-0.14.4.data/scripts/ds_ssh to /env/lib/conda/graphrag_raw/lib/python3.10/site-packages/deepspeed-0.14.4.data/scripts/ds_ssh
  Caused by: Operation not permitted (os error 1)
```
the source file that the other user is trying to hardlink to via `uv pip install deepspeed` is owned by me and it has the correct perms:
```
l /data/env/cache/uv/archive-v0/v9yFzmI6xnIw5rZHZhlUq/deepspeed-0.14.4.data/scripts/ds_ssh
-rwxrwxrwx 2 stas stas 680 Jul 26 23:05 /data/env/cache/uv/archive-v0/v9yFzmI6xnIw5rZHZhlUq/deepspeed-0.14.4.data/scripts/ds_ssh
```
I think it's the same problem. But I'm not 100% sure, since this is hardlinking.

@<user>

## Comment 1 (member)

Are the permissions `0o755`? And you want `0o777`?

## Comment 2 (none)

The perms of the source file are correct, but `uv` fails. why is it trying to change perms? I thought perhaps it's trying to force a+rwx (0777) to a+rw (0666)?

## Comment 3 (member)

The file gets moved. We then set the executable bit on it.

## Comment 4 (member)

It's intended to be this: https://github.com/pypa/pip/blob/0f21fb920647f07439c3ec9fb29579c0e00072ec/src/pip/_internal/utils/unpacking.py#L88. Perhaps it's wrong as-is.

## Comment 5 (none)

Everything works fine for the first user to win the race of being the first to install a new version of a package. The next user installing the same package version into a different conda env fails to install it.

## Comment 6 (none)

You meant this one, right? https://github.com/astral-sh/uv/actions/runs/10167135512/job/28118835463?pr=5615

I was able to overcome this problem by first nuking the cache where that package was residing.

```
rm -rf /data/env/cache/uv/archive-v0/3bJMARV6EJsb_nzOq2K_S
uv pip uninstall deepspeed
Uninstalled 1 package in 2.14s
 - deepspeed==0.14.4
dojo-a3-ghpc-61:1-|stas-inference ~> uv pip install deepspeed==0.14.4 --link-mode=copy  --no-deps
Resolved 1 package in 7ms
Installed 1 package in 2.33s
 + deepspeed==0.14.4
```

works with `UV_LINK_MODE=copy /home/<user>/uv pip install deepspeed` as well.

## Comment 7 (none)

Everything seems to work now! 

I repeated the install/uninstall many times by different users - not a hitch!

Thank you!

## Comment 8 (member)

Great!!!
