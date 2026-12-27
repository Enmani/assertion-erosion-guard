"""End-to-end tests: build a tiny git repo, erode its tests, run the guard."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "tools" / "test_integrity.py"

BASE_TEST = """\
def test_total():
    assert total() == 42
    assert total() > 0


def test_empty():
    assert total([]) == 0
"""


def git(repo, *args, **kw):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True,
        env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}, **kw)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_cart.py").write_text(BASE_TEST)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()

    def tearDown(self):
        self.tmp.cleanup()

    def commit(self, message="change"):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def run_guard(self):
        r = subprocess.run([sys.executable, str(GUARD), self.base],
                           cwd=self.repo, capture_output=True, text=True)
        return r.returncode, r.stdout

    def write(self, text, name="tests/test_cart.py"):
        (self.repo / name).write_text(text)

    def test_clean_change_passes(self):
        self.write(BASE_TEST + "\n\ndef test_more():\n    assert total([1]) == 1\n")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)

    def test_no_test_change_passes(self):
        (self.repo / "README.md").write_text("hi\n")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)

    def test_deleted_test_fails(self):
        self.write("def test_total():\n    assert total() == 42\n    assert total() > 0\n")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("tests-removed", out)

    def test_skip_marker_fails(self):
        self.write("import pytest\n\n\n@pytest.mark." + "skip(reason='flaky')\n" + BASE_TEST)
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("test-skipped-or-focused", out)

    def test_tautology_fails(self):
        self.write(BASE_TEST.replace("assert total() == 42", "assert " + "True"))
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("tautology-assertion", out)

    def test_assertion_drop_fails(self):
        self.write(BASE_TEST.replace("    assert total() > 0\n", ""))
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("assertions-removed", out)

    def test_deleted_file_fails(self):
        (self.repo / "tests" / "test_cart.py").unlink()
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("test-file-deleted", out)

    def test_waiver_passes_and_is_reported(self):
        (self.repo / "tests" / "test_cart.py").unlink()
        self.commit("remove legacy cart\n\nTest-Integrity-Waiver: cart module deleted")
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)
        self.assertIn("cart module deleted", out)

    def test_markers_in_strings_and_comments_pass(self):
        self.write(BASE_TEST + '\nNOTE = "we removed the old it.skip and assert True"\n'
                   "# pytest.mark.skip used to live here\n")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)

    def test_js_repo_erosion_fails(self):
        # an unseen JS repo: exact matcher loosened + tautology added
        (self.repo / "cart.test.ts").write_text(
            "it('totals', () => { expect(total()).toEqual(42); });\n")
        self.commit("add js tests")
        self.base = git(self.repo, "rev-parse", "HEAD").stdout.strip()
        (self.repo / "cart.test.ts").write_text(
            "it('totals', () => { expect(total()).toBeTruthy(); "
            "expect(x).toBe(x); });\n")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 1, out)
        self.assertIn("tautology-assertion", out)

    def test_renamed_file_passes(self):
        git(self.repo, "mv", "tests/test_cart.py", "tests/test_basket.py")
        self.commit()
        code, out = self.run_guard()
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
