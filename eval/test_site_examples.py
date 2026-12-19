#!/usr/bin/env python3
import os
import unittest

import harness
import site_examples as s

BINARY = os.environ.get("MONOT_BINARY") or harness.BINARY


class SiteExamples(unittest.TestCase):
    def test_fill_wants_every_example(self):
        page = "a<!-- example:one -->\nold\n<!-- /example -->b"
        self.assertEqual(s.fill(page, {"one": r"new \1"}), "a<!-- example:one -->\nnew \\1\n<!-- /example -->b")
        for parts in ({}, {"one": "x", "two": "y"}):
            with self.assertRaises(SystemExit):
                s.fill(page, parts)
        with self.assertRaises(SystemExit):
            s.fill("<!-- example:one -->\nold", {"one": "new"})

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_the_homepage_shows_what_the_binary_returns(self):
        with open(s.PAGE) as fh:
            page = fh.read()
        self.assertEqual(s.fill(page, s.blocks(BINARY)), page, "run python3 eval/site_examples.py")


if __name__ == "__main__":
    unittest.main()
