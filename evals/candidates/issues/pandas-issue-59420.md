# Unit Test/CI failing for multiple PRs

State: closed. Comments shown: 2 of 2.

## Body

Looks like there are issues with several of the unit tests. Below are just some examples of PRs affected. 

[https://github.com/pandas-dev/pandas/actions/runs/10222022864](file://<local-path>
[https://github.com/pandas-dev/pandas/actions/runs/10252584958](file://<local-path>
[https://github.com/pandas-dev/pandas/actions/runs/10230701585](file://<local-path>
[https://github.com/pandas-dev/pandas/actions/runs/10239338109](file://<local-path>

## Comment 1 (member)

Looks to be failing for a while now. At a quick glance a lot of the failures seem to be about wrong error messages, which I'm guessing have to do with a NumPy upgrade or something else. Not sure if @<user> has looked already

## Comment 2 (member)

Yeah the failures are also being discussed in https://github.com/pandas-dev/pandas/issues/59372 so going to centralize the discussion there.

Hoping to look into it today or tomorrow
