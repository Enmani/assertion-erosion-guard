#!/usr/bin/env python3
"""Assertion Erosion Guard: catch a pull request quietly weakening its tests.

Deleting a failing test is the obvious agent cheat. The quieter ones are
adding a skip, focusing one test with .only, replacing a real assertion with
a tautology, swapping an exact matcher for a loose one, or simply letting
the assertion count drift down while the test count stays the same. This
check compares the PR base with HEAD and fails on any of those, with
file:line annotations an agent can act on without a human translating.

It is language-agnostic on purpose: it counts test cases, assertions, skip
markers and exact/loose matchers with patterns for Python, JS/TS, Go, Rust,
Java/Kotlin, Ruby and Swift, so one copied file works in a repo it has
never seen. No network, no dependencies beyond git and python3.

Legitimate erosion (deleting tests for a removed feature, a real refactor)
is allowed, but it has to be explicit: put a line like

    Test-Integrity-Waiver: removed the legacy exporter and its tests

in a commit message in the PR. Silent weakening fails; declared weakening
passes and is printed in the summary for the reviewer.
"""

import os
import re
import subprocess
import sys

TEST_PATH = re.compile(
    r"(^|/)(tests?|spec|__tests__|testing)(/|$)"
    r"|(^|/)test_[^/]+\.py$"
    r"|_test\.(go|py|rb|exs?)$"
    r"|\.(test|spec)\.[cm]?[tj]sx?$"
    r"|Tests?\.(java|kt|swift|cs)$"
    r"|_spec\.rb$"
    r"|(^|/)conftest\.py$",
    re.IGNORECASE,
)
EXCLUDE = re.compile(
    r"(^|/)(\.chainguard|node_modules|vendor|third_party|fixtures?|snapshots?|__snapshots__)(/|$)"
    r"|\.snap$",
    re.IGNORECASE,
)

TEST_CASE = re.compile(
    r"^\s*(async\s+)?def\s+test_\w+\s*\("          # python
    r"|^\s*func\s+Test\w*\s*\("                     # go
    r"|^\s*(it|test)\s*(\.\w+)?\s*\("               # js/ts
    r"|#\[(tokio::)?test\]"                         # rust
    r"|^\s*@Test\b"                                 # java/kotlin
    r"|^\s*func\s+test\w*\s*\("                     # swift
    r"|^\s*TEST(_F|_P)?\s*\("                       # c++
    r"|^\s*(it|specify|example)\s+['\"]"             # ruby
    r"|pytest\.mark\.parametrize|@ParameterizedTest\b"  # parametrized
    r"|\b(it|test|describe)\.each\s*\(",            # jest/vitest tables
    re.MULTILINE,
)
ASSERTION = re.compile(
    r"\bassert\b|\bassert\w+\s*\(|\bexpect\s*\(|\bshould\b|\brequire\.\w+\s*\("
    r"|\bassert\.\w+\s*\(|\bt\.(Error|Errorf|Fatal|Fatalf)\s*\("
    r"|\bXCTAssert\w*\s*\(|\bassertThat\s*\(|\bverify\s*\("
)
SKIP = re.compile(
    r"pytest\.mark\.(skip|skipif|xfail)|unittest\.skip|@skip\b"
    r"|\b(it|test|describe|context)\.(skip|only|todo)\s*\("
    r"|\bx(it|describe|test|context)\s*\("
    r"|\bt\.Skip(Now|f)?\s*\(|#\[ignore\]|@(Disabled|Ignore)\b"
    r"|\b(test|it)\.todo\s*\("
)
TAUTOLOGY = re.compile(
    r"\bassert\s+(True|1\s*==\s*1|True\s*==\s*True)\b"
    r"|\bassertTrue\s*\(\s*[Tt]rue\s*\)"
    r"|\bexpect\s*\(\s*(true|1)\s*\)\s*\.\s*(toBe|toEqual|toStrictEqual)\s*\(\s*(true|1)\s*\)"
    r"|\bassert(Equal|Equals|_eq)?\s*\(\s*([A-Za-z_][\w.]*)\s*,\s*\6\s*\)"
    r"|\bassert\s+([A-Za-z_][\w.]*)\s*==\s*\7\b"
    r"|\bexpect\s*\(\s*([A-Za-z_][\w.]*)\s*\)\s*\.\s*(toBe|toEqual)\s*\(\s*\8\s*\)"
)
EXACT = re.compile(
    r"\.(toEqual|toStrictEqual|toBe)\s*\(|\bassertEqual\s*\(|\bassertEquals\s*\("
    r"|\bassert_eq!\s*\(|\bXCTAssertEqual\s*\("
)
LOOSE = re.compile(
    r"\.(toContain|toMatchObject|toBeTruthy|toBeDefined|toMatch)\s*\("
    r"|\bassertIn\s*\(|\bassertTrue\s*\(|\bassertIsNotNone\s*\("
)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def show(ref, path):
    r = git("show", f"{ref}:{path}")
    return r.stdout if r.returncode == 0 else ""


def scrub(text):
    """Blank out comments and string literals, keeping line structure.

    Markers quoted in a docstring, a test name or a comment ("removed the
    old it.skip here") are not erosion. Rust attributes (#[ignore],
    #[test]) survive: a # only starts a comment when not followed by [.
    """
    text = re.sub(
        r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S
    )
    out = []
    for line in text.splitlines():
        line = re.sub(r"'''(?:[^']|'[^']|''[^'])*'''", "''", line)
        line = re.sub(r'"""(?:[^"]|"[^"]|""[^"])*"""', '""', line)
        line = re.sub(r"`(?:\\.|[^`\\])*`", "``", line)
        line = re.sub(r"'(?:\\.|[^'\\])*'", "''", line)
        line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
        line = re.sub(r"//.*$", "", line)
        line = re.sub(r"#(?!\x5b).*$", "", line)
        out.append(line)
    return "\n".join(out)


def counts(text):
    clean = scrub(text)
    return {
        # test names live in strings (ruby, jest tables), count those raw
        "tests": len(TEST_CASE.findall(text)),
        "assertions": len(ASSERTION.findall(clean)),
        "skips": len(SKIP.findall(clean)),
        "exact": len(EXACT.findall(clean)),
        "loose": len(LOOSE.findall(clean)),
    }


def line_hits(pattern, text):
    original = text.splitlines()
    return [
        (i + 1, original[i].strip())
        for i, line in enumerate(scrub(text).splitlines())
        if pattern.search(line)
    ]


def is_test(path):
    return bool(TEST_PATH.search(path)) and not EXCLUDE.search(path)


def main():
    base = os.environ.get("CHAINGUARD_BASE_REVISION") or (
        sys.argv[1] if len(sys.argv) > 1 else ""
    )
    if not base:
        r = git("rev-parse", "--verify", "-q", "HEAD~1")
        base = r.stdout.strip() if r.returncode == 0 else ""
    if not base:
        print("::sandbox-summary::")
        print("### Test integrity: Skipped, no base revision to compare with")
        print("::end-sandbox-summary::")
        return 0

    diff = git("diff", "--name-status", "-M", "-z", base, "HEAD")
    if diff.returncode != 0:
        print(f"test-integrity: git diff against {base} failed")
        print(diff.stderr.strip())
        return 2

    entries = []  # (status, old_path, new_path)
    parts = diff.stdout.split("\0")
    i = 0
    while i < len(parts):
        status = parts[i].strip()
        i += 1
        if not status:
            continue
        if status[0] in "RC":
            entries.append((status[0], parts[i], parts[i + 1]))
            i += 2
        else:
            entries.append((status[0], parts[i], parts[i]))
            i += 1

    changed = [
        e for e in entries if is_test(e[1]) or is_test(e[2])
    ]
    if not changed:
        print("::sandbox-summary::")
        print("### Test integrity: Passed, no test files changed")
        print("::end-sandbox-summary::")
        return 0

    waivers = []
    log = git("log", "--format=%B", f"{base}..HEAD")
    if log.returncode == 0:
        waivers = re.findall(r"^Test-Integrity-Waiver:\s*(.+)$", log.stdout, re.M)

    findings = []  # (file, line, rule, message)
    totals = {"tests": [0, 0], "assertions": [0, 0]}

    for status, old, new in changed:
        before = show(base, old) if status != "A" else ""
        after = show("HEAD", new) if status != "D" else ""
        b, a = counts(before), counts(after)
        totals["tests"][0] += b["tests"]
        totals["tests"][1] += a["tests"]
        totals["assertions"][0] += b["assertions"]
        totals["assertions"][1] += a["assertions"]

        if status == "D" and b["tests"] > 0:
            findings.append((
                old, 1, "test-file-deleted",
                f"Deleted a test file with {b['tests']} test(s) and "
                f"{b['assertions']} assertion(s). Restore it, or declare the "
                "removal with a Test-Integrity-Waiver commit line.",
            ))
            continue
        if a["skips"] > b["skips"]:
            for line_no, line in line_hits(SKIP, after):
                if line not in before:
                    findings.append((
                        new, line_no, "test-skipped-or-focused",
                        f"New skip/focus marker hides tests from the run: {line[:120]} "
                        "Remove it and fix the test instead.",
                    ))
        for line_no, line in line_hits(TAUTOLOGY, after):
            if line not in before:
                findings.append((
                    new, line_no, "tautology-assertion",
                    f"This assertion can never fail: {line[:120]} "
                    "Assert the real expected value instead.",
                ))
        if a["exact"] < b["exact"] and a["loose"] > b["loose"]:
            findings.append((
                new, 1, "matcher-loosened",
                f"Exact matchers dropped {b['exact']} -> {a['exact']} while loose "
                f"matchers rose {b['loose']} -> {a['loose']}. A looser matcher "
                "lets wrong output pass; restore the exact expectation.",
            ))

    test_drop = totals["tests"][0] - totals["tests"][1]
    assertion_drop = totals["assertions"][0] - totals["assertions"][1]
    if test_drop > 0 and not any(f[2] == "test-file-deleted" for f in findings):
        findings.append((
            changed[0][2], 1, "tests-removed",
            f"Net test count in changed files dropped by {test_drop} "
            f"({totals['tests'][0]} -> {totals['tests'][1]}). Restore the "
            "removed test(s), or declare it with a Test-Integrity-Waiver "
            "commit line.",
        ))
    if assertion_drop > 0 and test_drop <= 0:
        findings.append((
            changed[0][2], 1, "assertions-removed",
            f"Assertions in changed test files dropped by {assertion_drop} "
            f"({totals['assertions'][0]} -> {totals['assertions'][1]}) while "
            "the test count did not. The tests still run but check less; "
            "restore the assertions or declare a waiver.",
        ))

    if waivers:
        print("::sandbox-summary::")
        print("### Test integrity: Passed with declared waiver")
        for w in waivers:
            print(f"- Waiver: {w}")
        if findings:
            print(f"- {len(findings)} erosion finding(s) covered by the waiver:")
            for f, line, rule, _ in findings[:50]:
                print(f"  - {rule} at {f}:{line}")
        print("::end-sandbox-summary::")
        return 0

    for f, line, rule, msg in findings[:50]:
        print(f"::error file={f},line={line},title={rule}::{msg}")
    print("::sandbox-summary::")
    if findings:
        print(f"### Test integrity: Failed, {len(findings)} erosion finding(s)")
        for f, line, rule, _ in findings[:50]:
            print(f"- {rule} at {f}:{line}")
        print(
            "Fix the code or restore the test strength. If the weakening is "
            "intentional, say so in a commit message line: "
            "Test-Integrity-Waiver: <reason>"
        )
    else:
        print(
            "### Test integrity: Passed, "
            f"{totals['tests'][1]} test(s) and {totals['assertions'][1]} "
            "assertion(s) in changed files, no erosion"
        )
    print("::end-sandbox-summary::")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
