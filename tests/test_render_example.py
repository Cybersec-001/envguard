"""envguard init: the generated template explains itself."""
import unittest

from envguard.scanner import Report, render_example


class RenderExampleTests(unittest.TestCase):
    def test_the_header_comes_first(self):
        report = Report(used_vars={"B_VAR": ("a.py", 1), "A_VAR": ("a.py", 2)})
        lines = render_example(report).splitlines()
        self.assertTrue(lines[0].startswith("# Variables this project reads"))
        self.assertEqual(lines[1:], ["A_VAR=", "B_VAR="])

    def test_declared_and_used_are_merged_without_duplicates(self):
        report = Report(used_vars={"SHARED": ("a.py", 1)}, declared_vars={"SHARED", "EXTRA"})
        self.assertEqual(render_example(report).splitlines()[1:], ["EXTRA=", "SHARED="])

    def test_an_empty_project_still_gets_the_header(self):
        body = render_example(Report())
        self.assertTrue(body.startswith("# Variables this project reads"))
        self.assertEqual(body.count("\n"), 1)
