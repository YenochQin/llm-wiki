import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import research_wiki


class GapMapTests(unittest.TestCase):
    def test_links_keep_the_source_note_when_questions_are_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp).resolve()
            wiki = vault / "wiki"
            for directory in ("papers", "sources/papers", "graph"):
                (wiki / directory).mkdir(parents=True)
            (wiki / "sources/papers/first.md").write_text("Prepared source\n", encoding="utf-8")
            first = (
                "## Evidence Pack\n\n- Evidence ^E1\n\n## Open questions\n"
                "- Why [[#^E1|evidence]]? See [[#Evidence Pack]]. "
                "Keep [[second#^E1]], [[## search]], `literal [[#^E1]]`, and \\[[#^E1]].\n"
            )
            (wiki / "papers/first.md").write_text(first, encoding="utf-8")
            (wiki / "papers/second.md").write_text(
                "## Evidence Pack\n\n- Different evidence ^E1\n\n## Open questions\n"
                "- What follows from [[#^E1]]?\n",
                encoding="utf-8",
            )

            with patch.object(research_wiki, "active_content_paths", return_value=SimpleNamespace(root_dir=vault)):
                with contextlib.redirect_stdout(io.StringIO()):
                    research_wiki.rebuild_open_questions(str(wiki))

            result = (wiki / "graph/open_questions.md").read_text(encoding="utf-8")
            self.assertIn(
                "- [paper/first] Why [[wiki/papers/first#^E1|evidence]]? See [[wiki/papers/first#Evidence Pack]]. "
                "Keep [[second#^E1]], [[## search]], `literal [[#^E1]]`, and \\[[#^E1]].\n",
                result,
            )
            self.assertIn("- [paper/second] What follows from [[wiki/papers/second#^E1]]?\n", result)
            self.assertEqual((wiki / "papers/first.md").read_text(encoding="utf-8"), first)
