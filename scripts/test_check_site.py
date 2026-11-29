import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from check_site import SiteParser, main


class SiteParserTests(unittest.TestCase):
    def test_collects_relative_and_root_relative_files(self) -> None:
        parser = SiteParser()
        parser.feed(
            '<link href="./styles.css?v=2">'
            '<img src="/assets/../seal.svg" alt="">'
            '<a href="notes%20and%20figures.pdf#page=2"></a>'
        )
        self.assertEqual(parser.local_paths, {"styles.css", "seal.svg", "notes and figures.pdf"})

    def test_ignores_nonlocal_and_same_page_references(self) -> None:
        parser = SiteParser()
        parser.feed(
            '<a href="https://example.com/file"></a>'
            '<img src="//example.com/logo.svg" alt="">'
            '<a href="mailto:hello@example.com"></a>'
            '<a href="#about"></a><a href="?view=full"></a><a href="/"></a>'
        )
        self.assertEqual(parser.local_paths, set())


class SiteValidationTests(unittest.TestCase):
    def test_accepts_valid_page_with_existing_asset_and_label(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / "index.html"
            index.write_text(
                '<html lang="en"><head><link href="/styles.css"></head><body>'
                '<h1 id="title">Profile</h1><section aria-labelledby="title">'
                '</section></body></html>',
                encoding="utf-8",
            )
            (root / "styles.css").write_text("body { margin: 0; }", encoding="utf-8")
            output = StringIO()
            with patch("check_site.ROOT", root), patch("check_site.INDEX", index), redirect_stdout(
                output
            ):
                result = main()

        self.assertEqual(result, 0)
        self.assertIn("site check passed: 1 local references validated", output.getvalue())

    def test_rejects_broken_assets_and_accessibility_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / "index.html"
            index.write_text(
                '<html><body><h1 id="title">Profile</h1><h1 id="title">Duplicate</h1>'
                '<section aria-labelledby="missing-title"></section>'
                '<img src="/missing.svg"></body></html>',
                encoding="utf-8",
            )
            output = StringIO()
            with patch("check_site.ROOT", root), patch("check_site.INDEX", index), redirect_stdout(
                output
            ):
                result = main()

        self.assertEqual(result, 1)
        for error in (
            "missing local files: missing.svg",
            "duplicate ids: title",
            "missing aria-labelledby targets: missing-title",
            "expected one h1, found 2",
            "images missing alt attributes: 1",
            "html element is missing a lang attribute",
        ):
            with self.subTest(error=error):
                self.assertIn(f"error: {error}", output.getvalue())
        self.assertNotIn("site check passed", output.getvalue())
