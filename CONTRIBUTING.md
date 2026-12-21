# Contributing

Run python -m unittest discover -s tests from the project root. Tests use fictional listings and require no credentials. Include an offline regression test with each bug fix.

For feedback, report the Python version, operating system, expected and observed result, and a minimal invented example. Replace board names, employers and URLs with fictional values. Never post your database, HTML report, CV, shell history or actual application details.

Useful pilot feedback includes whether a title filter missed a role, whether two distinct roles were flagged and whether the evidence selection helped. Describe the failure with fictional text. Maintainers should reproduce the case, record the test and link the fix before closing the issue.

## First contribution

Try python demo.py. In tests/test_search.py, add a fictional case showing that a title like "Directorate" should not match "Director". Another useful case is two roles at the same employer with the same title but different locations. Verify neither card gets a duplicate warning.

Run python -m unittest discover -s tests before opening a pull request. Describe the behaviour you protected and include only the test changes. If you find a bug, explain the expected decision before changing the scoring rules.

For the qualification preview, use examples/qualification.json as a fictional
fixture. Add regression tests for assessed zero versus unknown, stale or
unavailable postings, distinct requisition IDs, and failures before any
future provider or workflow integration. Keep examples free of real candidate
records and credentials.
