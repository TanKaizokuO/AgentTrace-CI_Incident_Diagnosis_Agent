# CI: debugging timeouts

State: closed. Comments shown: 1 of 1.

## Body

Frequently I'll see a CI run has a failure where a build was cancelled after 180 minutes.  I'll also sometimes see local test runs get stalled somewhere in the io tests.  I'm tentatively assuming these have the same cause.

Could we configure the CI to report the PYTEST_CURRENT_TEST [environment](https://docs.pytest.org/en/7.1.x/example/simple.html#pytest-current-test-environment-variable
) variable when a timeout occurs?  cc @<user> 

The same rabbit hole led me to some options for flaky tests:
https://learn.microsoft.com/en-us/previous-versions/azure/devops/2017/dec-11-vsts?view=tfs-2017#identify-flaky-tests
https://docs.pytest.org/en/7.1.x/explanation/flaky.html#plugins

## Comment 1 (member)

Closing as not actionable.
