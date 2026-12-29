# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import context_tool as m

class Guards(unittest.TestCase):
    def test_valid_scope(self):
        self.assertEqual(m.guard_uri("viking://resources/approved/abcd/test.md","approved"),"viking://resources/approved/abcd/test.md")

    def test_scope_and_traversal(self):
        for uri in ("viking://user/memories/a.md",
                    "viking://resources/approved/../x.md",
                    "viking://resources/approved/%2e%2e/x.md",
                    "viking://resources/approvedx/a.md",
                    "viking://resources/approved/a//b.md"):
            with self.assertRaises(ValueError):
                m.guard_uri(uri,"approved")

    def test_stage_file_size_scope_and_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(m,"INBOX",root):
                (root/"good.md").write_text("synthetic test",encoding="utf-8")
                self.assertEqual(m.eligible_file("good.md")[1],b"synthetic test")
                (root/"bad.md").write_text("-----BEGIN PRIVATE KEY-----",encoding="utf-8")
                (root/"alias.md").symlink_to(root/"good.md")
                for name in ("../good.md","bad.md","alias.md","good.pdf",".hidden.md","missing.md"):
                    with self.assertRaises(ValueError):
                        m.eligible_file(name)
                (root/"large.md").write_bytes(b"a"*(m.MAX_FILE+1))
                with self.assertRaises(ValueError):m.eligible_file("large.md")

    def test_unregistered_rejected_before_read(self):
        class ShouldNotRead:
            def read(self,uri): raise AssertionError("unregistered content must not be read")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(m,"STALE",Path(tmp)/"registry.json"):
                with self.assertRaises(ValueError):
                    m.entry(ShouldNotRead(),"viking://resources/approved/a/t.md","approved")

if __name__=="__main__": unittest.main()
