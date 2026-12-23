# CI: docstring check failing with Segmentation fault

State: closed. Comments shown: 4 of 4.

## Body

#### CI failing
"CI / Checks (pull_request)" is failing repeatedly with:
```
2021-11-23T14:38:53.7695817Z ci/code_checks.sh: line 100:  8142 Segmentation fault      (core dumped) 
```

[logs_205535.zip](https://github.com/pandas-dev/pandas/files/7589379/logs_205535.zip)

## Comment 1 (contributor)

This is still happening

## Comment 2 (member)

Tried reproducing locally without sucess

## Comment 3 (contributor)

Thanks. It seems very random, See #44630 for my comment.

## Comment 4 (contributor)

Haven't seen this in a while, so Close
