import json
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

import frontmatter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import prepare_paper_source


class PreparePaperSourcePathTests(unittest.TestCase):
    def test_portable_pdf_source_rewrites_windows_zotero_storage_path(self) -> None:
        path = PureWindowsPath(
            r"E:\Literatures\Zotero\data\storage\4JD8LMPB\Paper.pdf"
        )

        self.assertEqual(
            prepare_paper_source._portable_pdf_source(path),
            "${Zotero data directory}/storage/4JD8LMPB/Paper.pdf",
        )

    def test_portable_pdf_source_preserves_non_zotero_path(self) -> None:
        path = Path("/tmp/raw/papers/Paper.pdf")

        self.assertEqual(prepare_paper_source._portable_pdf_source(path), str(path))


class PreparePaperSourceTitleTests(unittest.TestCase):
    def test_cover_title_match_allows_cover_noise_prefix(self) -> None:
        title = (
            "PAPER Large-scale multiconfiguration Dirac-Hartree-Fock "
            "calculations of atomic data"
        )
        heading = (
            "Large-scale multiconfiguration Dirac-Hartree-Fock "
            "calculations of atomic data"
        )

        self.assertTrue(
            prepare_paper_source._cover_title_heading_matches(heading, title)
        )

    def test_title_match_does_not_drop_similar_numbered_section(self) -> None:
        title = (
            "The Gaia-ESO Survey: Homogenisation of stellar parameters "
            "and elemental abundances"
        )
        full_md = f"""# {title}

Opening text.

## 3.2. The homogenisation flow: From stellar parameters to elemental abundances

Section content that must remain.
"""

        body, _, _, _ = prepare_paper_source._transform_markdown(
            full_md,
            "gaia-eso",
            title,
        )

        self.assertIn(
            "3.2. The homogenisation flow: From stellar parameters to elemental abundances",
            body,
        )
        self.assertIn("Section content that must remain.", body)

    def test_prepare_preserves_multilevel_titles_sections_and_figure_association(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "filename-unrelated-to-title.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")
            cache_root = root / "cache"
            cache = cache_root / prepare_paper_source._sha16_of_file(pdf)
            cache.mkdir(parents=True)
            (cache / "paper.md").write_text(
                "## MinerU Integration Test\n\n## Abstract\n\nAbstract text.\n\n"
                "### 1 Introduction\n\nBody text.\n\n![Figure 1](images/figure.jpg)\n\n"
                "![Figure 2](images/chart.jpg)\n\n"
                "## References\n\nReference text.\n",
                encoding="utf-8",
            )
            (cache / "paper.json").write_text(json.dumps([
                {"type": "text", "text": "MinerU Integration Test", "text_level": 2, "page_idx": 0},
                {"type": "text", "text": "Abstract", "text_level": 2, "page_idx": 0},
                {"type": "text", "text": "Abstract text.", "page_idx": 0},
                {"type": "text", "text": "1 Introduction", "text_level": 3, "page_idx": 1},
                {"type": "image", "img_path": "images/figure.jpg", "img_caption": ["Figure 1: Test image."], "page_idx": 1},
                {"type": "chart", "img_path": "images/chart.jpg", "chart_caption": ["Figure 2: Test chart $ x ^ { 2 } $."], "page_idx": 1},
                {"type": "text", "text": "References", "text_level": 2, "page_idx": 2},
            ]), encoding="utf-8")
            (cache / "images").mkdir()
            (cache / "images" / "figure.jpg").write_bytes(b"image fixture")
            (cache / "images" / "chart.jpg").write_bytes(b"chart fixture")

            result = prepare_paper_source.prepare(
                pdf, root / "raw", cache_root=cache_root, backend="api",
                output_dir=root / "prepared", project_root=root,
            )
            post = frontmatter.load(root / result["prepared_path"])

            self.assertTrue(result["usable"])
            self.assertEqual(result["mineru_backend"], "api")
            self.assertEqual(result["mineru_extraction"], "cache")
            self.assertEqual(result["title"], "MinerU Integration Test")
            self.assertIn("# MinerU Integration Test", post.content)
            self.assertIn("Reference text.", post.content)
            self.assertEqual(post["totalPages"], 3)
            self.assertEqual([s["heading"] for s in post["sections"]], [
                "MinerU Integration Test", "Abstract", "1 Introduction", "References",
            ])
            self.assertEqual(post["figures"][0]["section"], "1 Introduction")
            self.assertEqual([f["label"] for f in post["figures"]], ["Figure 1", "Figure 2"])
            self.assertEqual(post["figures"][1]["section"], "1 Introduction")
            self.assertEqual(post["figures"][1]["caption"], "Figure 2: Test chart $x^{2}$.")
            self.assertTrue((root / "prepared" / post["figures"][0]["path"]).exists())
            self.assertTrue((root / "prepared" / post["figures"][1]["path"]).exists())

    def test_prepare_preserves_inline_abstract_after_repeated_title(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / "paper.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")
            cache_root = root / "cache"
            cache = cache_root / "local" / prepare_paper_source._sha16_of_file(pdf)
            cache.mkdir(parents=True)
            title = "Laser cooling of neutral atoms"
            abstract = "We cool atoms on a narrow optical transition."
            (cache / "paper.md").write_text(
                f"# {title}\n\n# {title}\n\nAuthor and affiliation.\n\n"
                f"Abstract. {abstract}\n\n## 1. Introduction\n\n"
                "Abstract: this line in the introduction is prose.\n\n"
                "## Acknowledgments\n\nAbstract. This remains excluded.\n",
                encoding="utf-8",
            )
            (cache / "paper.json").write_text(json.dumps([
                {"type": "text", "text": title, "text_level": 1, "page_idx": 0},
                {"type": "text", "text": title, "text_level": 1, "page_idx": 1},
                {"type": "text", "text": f"Abstract. {abstract}", "page_idx": 1},
                {"type": "text", "text": "1. Introduction", "text_level": 2, "page_idx": 1},
                {"type": "text", "text": "Abstract: this line in the introduction is prose.", "page_idx": 1},
            ]), encoding="utf-8")

            result = prepare_paper_source.prepare(
                pdf, root / "raw", cache_root=cache_root, backend="local",
                output_dir=root / "prepared", project_root=root,
            )
            post = frontmatter.load(root / result["prepared_path"])

            self.assertEqual(result["abstract_excerpt"], abstract)
            self.assertEqual(post.content.count(f"# {title}"), 1)
            self.assertIn(f"# Abstract\n\n{abstract}\n\n# 1. Introduction", post.content)
            self.assertNotIn("Author and affiliation.", post.content)
            self.assertIn("Abstract: this line in the introduction is prose.", post.content)
            self.assertNotIn("This remains excluded.", post.content)
            self.assertEqual(
                [section for section in post["sections"] if section["heading"] == "Abstract"],
                [{"heading": "Abstract", "page": 1, "figures": 0}],
            )

    def test_local_backend_uses_only_its_own_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            pdf = root / "paper.pdf"
            pdf.write_bytes(b"%PDF-1.7\n")
            cache_root = root / "cache"
            pdf_hash = prepare_paper_source._sha16_of_file(pdf)

            def populate(path: Path, cache: Path, body: str) -> None:
                cache.mkdir(parents=True, exist_ok=True)
                (cache / f"{path.stem}.md").write_text(f"# Test paper\n\n## Abstract\n\n{body}\n", encoding="utf-8")
                (cache / f"{path.stem}.json").write_text(json.dumps([
                    {"type": "text", "text": "Test paper", "text_level": 1, "page_idx": 0},
                    {"type": "text", "text": "Abstract", "text_level": 2, "page_idx": 0},
                ]), encoding="utf-8")

            populate(pdf, cache_root / pdf_hash, "Cloud extraction marker.")

            def local(path: Path, cache: Path) -> None:
                self.assertEqual(cache, cache_root / "local" / pdf_hash)
                populate(path, cache, "Local extraction marker.")

            options = {"cache_root": cache_root, "output_dir": root / "prepared", "project_root": root}
            with (
                patch.dict("os.environ", {"MINERU_BACKEND": "local"}),
                patch.object(prepare_paper_source._mineru, "_extract_via_local", side_effect=local) as parser,
                patch.object(prepare_paper_source._mineru, "_extract_via_api") as cloud,
            ):
                first = prepare_paper_source.prepare(pdf, root / "raw", **options)
                again = prepare_paper_source.prepare(pdf, root / "raw", **options)
                explicit_api = prepare_paper_source.prepare(pdf, root / "raw", backend="api", **options)

            parser.assert_called_once()
            cloud.assert_not_called()
            self.assertTrue(first["usable"])
            self.assertEqual(first["mineru_backend"], "local")
            self.assertEqual(first["mineru_extraction"], "parsed")
            self.assertEqual(again["mineru_extraction"], "cache")
            self.assertTrue(again["prepared_source_reused"])
            self.assertEqual(explicit_api["mineru_backend"], "api")
            self.assertEqual(explicit_api["mineru_extraction"], "cache")
            self.assertTrue(explicit_api["prepared_source_reused"])
            self.assertIn("Local extraction marker.", (root / first["prepared_path"]).read_text(encoding="utf-8"))

    def test_abstract_excerpt_excludes_authors_and_following_sections(self) -> None:
        body = (
            "# Paper title\n\nAuthor and institution.\n\n## ABSTRACT\n\n"
            "The actual abstract.\n\n# 1. Introduction\n\nFollowing section.\n"
        )

        self.assertEqual(
            prepare_paper_source._build_abstract_excerpt(body),
            "The actual abstract.",
        )

    def test_abstract_excerpt_accepts_spaced_bold_and_plain_labels(self) -> None:
        for heading in ("**A B S T R A C T**", "# A B S T R A C T", "**Abstract**", "Abstract"):
            with self.subTest(heading=heading):
                body = ("# Paper\n\nAuthor and keywords.\n\n" + heading +
                        "\n\nStates 5??24??.\n\n**1. Introduction**\nFollowing text.")
                self.assertEqual(prepare_paper_source._build_abstract_excerpt(body), "States 5??24??.")

    def test_missing_explicit_abstract_does_not_return_cover_as_abstract(self) -> None:
        self.assertEqual(prepare_paper_source._build_abstract_excerpt(
            "# Paper\nAuthor and institution.\n# 1. Introduction\nBody."), "")

    def test_cached_manifest_is_refreshed_with_current_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            md = cache / "paper.md"
            blocks = cache / "paper.json"
            md.write_text("# MinerU Integration Test\n", encoding="utf-8")
            blocks.write_text(json.dumps([
                {"type": "text", "text": "MinerU Integration Test", "text_level": 1, "page_idx": 0},
            ]), encoding="utf-8")
            manifest = cache / "manifest.json"
            manifest.write_text('{"sections": [], "allFigures": [], "totalPages": 1}', encoding="utf-8")

            prepare_paper_source._normalize_cache(cache, md, blocks)

            refreshed = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(prepare_paper_source._detect_title(refreshed), "MinerU Integration Test")

    def test_plain_text_title_starts_body_when_mineru_emits_no_markdown_headings(self) -> None:
        title = "Bose-Einstein Condensation of Erbium"
        full_md = f"""{title}

K. Aikawa, A. Frisch, and F. Ferlaino

We report on the achievement of Bose-Einstein condensation of erbium atoms.

DOI: 10.1103/PhysRevLett.108.210401
"""

        body, _, _, _ = prepare_paper_source._transform_markdown(
            full_md,
            "aikawa-2012-erbium",
            title,
        )

        self.assertIn(f"# {title}", body)
        self.assertIn(
            "We report on the achievement of Bose-Einstein condensation of erbium atoms.",
            body,
        )

    def test_plain_text_title_starts_body_after_junk_masthead_headings(self) -> None:
        title = "Nuclear-structure correction to the Lamb shift"
        full_md = f"""# PHYSICAL REVIEW A
## ATOMIC, MOLECULAR, AND OPTICAL PHYSICS
## RAPID COMMUNICATIONS

{title}

K. Pachucki, D. Leibfried, and T. W. Hänsch

The nuclear-structure correction is evaluated for the Lamb shift.
"""

        body, _, _, _ = prepare_paper_source._transform_markdown(
            full_md,
            "pachucki_1993_Nuclearstructure",
            title,
        )

        self.assertIn(f"# {title}", body)
        self.assertIn(
            "The nuclear-structure correction is evaluated for the Lamb shift.",
            body,
        )


if __name__ == "__main__":
    unittest.main()
