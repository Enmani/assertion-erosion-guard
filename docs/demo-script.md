# Demo script (3 minutes max)

Record at 1080p, terminal + GitHub PR side by side. No face cam needed;
voiceover or captions. Every claim below is already true of the repo.

## 0:00–0:25 — The problem

"Your coding agent hit a failing test. It has two options: fix the code,
or make the test stop complaining. Guess which one it picks at 2 a.m."

Show a PR diff where `assert reserve(10, 3) == 7` became `assert True`.
CI is green. Nothing looks wrong.

## 0:25–1:10 — The catch

Open the PR. Chainguard Checks runs Assertion Erosion Guard and fails it:
annotation on the exact line, rule `tautology-assertion`, summary listing
the finding and how to fix it. Point out the summary is written so the
agent itself can act on it without a human translating.

## 1:10–1:50 — Not just tautologies

Quick montage of the other erosions, one line each: deleted test file,
new `it.skip`, `.only` focus, `toEqual` swapped for `toBeTruthy`,
assertion count drifting down while tests still "pass". Mention the
waiver: legitimate removal is allowed, but it has to be declared in a
commit message, and the declaration is printed for the reviewer.

## 1:50–2:25 — The fix

Restore the real assertion, push. Check passes. Merge. This is the best
save: same PR, fail then pass, nothing about the Check changed.

## 2:25–3:00 — Reuse

"One file. Copy `.chainguard/ci/test-integrity.yaml` into your repo.
No network, no dependencies beyond git and python. It passes when no
tests changed, and it works in repos it has never seen — Python, JS/TS,
Go, Rust, Java, Ruby, Swift, C++."

End card: repo URL + "Silent weakening fails. Declared weakening passes."
