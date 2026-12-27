# Assertion Erosion Guard

A Chainguard Check that fails a pull request which quietly weakens its own
tests. It appears on pull requests as `presubmit / test-integrity / test-integrity`.

Deleting a failing test is the obvious way for a coding agent to make CI
green. The quieter ways are the ones reviewers miss:

- adding a skip, xfail, `.only`, `#[ignore]` or `@Disabled` marker,
- replacing a real assertion with a tautology (`assert True`,
  `expect(true).toBe(true)`, `assertEqual(x, x)`),
- swapping an exact matcher (`toEqual`, `assertEqual`) for a loose one
  (`toContain`, `toBeTruthy`, `assertIn`),
- letting the assertion count drift down while the test count stays put,
- deleting a whole test file, or a net drop in test cases.

This Check compares the pull request base (`CHAINGUARD_BASE_REVISION`) with
HEAD, counts test cases, assertions, skip markers and exact/loose matchers
in the changed test files, and reports each erosion as a `file:line`
annotation that says what to do instead — clear enough for the agent that
caused it to fix it without a human translating. It is language-agnostic:
patterns cover Python, JS/TS, Go, Rust, Java/Kotlin, Ruby, Swift and C++,
so the same file works in a repository it has never seen. It needs no
network access and passes when no test files changed.

## Install

Copy one file into your repository:

```bash
mkdir -p .chainguard/ci
cp path/to/assertion-erosion-guard/.chainguard/ci/test-integrity.yaml .chainguard/ci/
```

If your repository uses the single-file `.chainguard/ci.yaml` layout, copy
it to `.chainguard/test-integrity.yaml` instead. That is the whole install:
the guard script is embedded in the YAML, and the environment only declares
`bash`, `git` and `python-3.13`.

It is a required check by default. To report without blocking while you
clean up existing erosion, add `advisory: true` under the check.

## Declaring intentional weakening

Deleting tests for a removed feature is legitimate — it just has to be
explicit instead of silent. Put a line in a commit message in the pull
request:

```
Test-Integrity-Waiver: removed the legacy exporter and its tests
```

The check then passes and prints the waiver and the findings it covered in
the summary, where a reviewer can see them.

## What it does not do

It counts, it does not run your tests or judge whether an assertion is
*good*. A determined agent can add meaningless assertions to offset removed
ones; tautologies are caught, padding is a review problem. Markers inside
string literals in test fixtures can false-positive; construct those
strings dynamically or use a waiver.

## Repository layout

- `.chainguard/ci/test-integrity.yaml` — the Check, ready to copy.
- `tools/test_integrity.py` — the same guard as a standalone script
  (`python3 tools/test_integrity.py <base-revision>`).
- `tests/test_checker.py` — end-to-end tests that build a tiny git repo,
  erode its tests six ways, and check the guard's verdict each time.
- `src/inventory.py`, `tests/test_inventory.py` — a small demo module used
  for the best-save pull request.

Run the tests with `python3 -m unittest discover -s tests`.
Validate the Check offline with `chainctl checks validate .`.

## Best save

Planted on purpose, as the Checkmate rules allow: a pull request weakens
`tests/test_inventory.py` (skip marker plus a tautology) to hide a stock
bug, this Check fails it with annotations, then the bug is fixed, the test
strength restored, and the Check passes. Link and demo video are added
here during the hackathon window.

## Credits

Built for Checkmate: The Chainguard Checks Hackathon (WeMakeDevs ×
Chainguard), track "Keep Your Agent in Check". The one-file plug-and-play
shape, annotation format and summary block follow the conventions in
[erikaheidi/checks-examples](https://github.com/erikaheidi/checks-examples);
the erosion rules are original. MIT licensed.
