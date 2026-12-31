#!/usr/bin/env python3
"""Tests for the second entrance: a ready-made style -> our DESIGN.md.

No network: the Google Fonts answers are stubs shaped like the real ones of 2026-12-28. The export
is made up, because a real one is not ours to put in a repository.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import adopt_style
import analyze

HERE = Path(__file__).parent
EXPORT = HERE / "fixtures" / "style-export.md"
PARSER = HERE.parents[1] / "design-md-to-app" / "scripts" / "parse_design_md.py"
FONT = "ZZ-Sans (custom: Zanzibar Sans)"

PLAN = {
    "name": "Mini Shop",
    "colors": {
        "background": "Paper", "surface-container": "Mist", "on-surface": "Ink",
        "on-surface-variant": "Ash", "primary": "Ink", "on-primary": "White", "outline": "Ink",
        "tertiary": "Ember", "on-tertiary": "Ink",
        "error": {"value": "#b3261e", "why": "the source has none"}, "on-error": "White"},
    "fonts": {FONT: {"use": "Barlow", "alternative": "Inter", "why": "narrower than the other"}},
    "typography": {"h1": {"step": "display", "font": FONT, "weight": 600},
                   "body-md": {"step": "body", "font": FONT, "weight": 400}},
    "rounded": {"none": "cards", "sm": "buttons"},
    "components": {"button-primary": {"backgroundColor": "{colors.primary}",
                                      "textColor": "{colors.on-primary}", "padding": "12px 20px"}},
    "prose": {"overview": "A calm shop.", "layout": "One column.", "elevation": "Flat.",
              "shapes": "Almost square.", "components": "Solid buttons.",
              "do": ["keep it short"], "dont": ["use gradients"]},
}


def google(url):
    """The CSS API: a catalogue family from /s/, a phantom 200 from /l/, 400 for the rest."""
    if "Helvetica" in url:
        return 200, "src: url(https://fonts.gstatic.com/l/font?kit=x)"
    if "950" in url or not any(f in url for f in ("Barlow", "Inter")):
        return 400, ""
    return 200, "src: url(https://fonts.gstatic.com/s/x/v1/x.ttf)"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out, self.workflow = Path(tmp.name) / "style", Path(tmp.name) / ".workflow"
        self.plan = copy.deepcopy(PLAN)
        patch = mock.patch.object(adopt_style, "_fetch", side_effect=google)
        self.fetch = patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(self.run_cli("read", EXPORT, "--out", self.out)[0], 0)

    def run_cli(self, *args):
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            code = adopt_style.main([str(a) for a in args])
        return code, text.getvalue()

    def build(self, *flags):
        path = self.out / "adopt.json"
        path.write_text(json.dumps(self.plan), encoding="utf-8")
        return self.run_cli("build", path, "--out", self.out, *flags)

    def refused(self, expected):
        code, text = self.build()
        self.assertEqual(code, 1, text)
        self.assertIn(expected, text)
        self.assertFalse((self.out / "DESIGN.md").exists())

    def staged(self):
        code, text = self.build()
        self.assertEqual(code, 0, text)
        r = subprocess.run([sys.executable, str(PARSER), str(self.out / "DESIGN.md")],
                           capture_output=True, text=True, check=True)
        return json.loads(r.stdout)["frontmatter"]


class Read(Base):
    def test_the_tables_become_facts(self):
        s = json.loads((self.out / "style.json").read_text())
        self.assertEqual(s["colors"]["Paper"]["value"], "#f6f4f2")
        self.assertEqual(s["steps"]["display"]["size"], "48px")
        self.assertEqual(s["fonts"][FONT]["suggested"], ["Helvetica Neue", "Inter"])
        self.assertEqual(s["radius"], {"cards": "0px", "buttons": "3px"})
        self.assertEqual(s["similar"], ["Pemba Coffee"])

    def test_the_export_folder_ignores_itself(self):
        self.assertEqual((self.out / ".gitignore").read_text(), "*\n")

    def test_another_markdown_file_is_not_an_export(self):
        other = self.out / "other.md"
        other.write_text("# Notes\n\n## Colors\n\nblue\n")
        self.assertEqual(self.run_cli("read", other, "--out", self.out)[0], 2)

    def test_a_changed_colour_table_is_said_not_guessed(self):
        other = self.out / "other.md"
        other.write_text(EXPORT.read_text().replace("| Name | Value |", "| Label | Hex |"))
        code, text = self.run_cli("read", other, "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("format", text)


    def reread(self, *swaps):
        text = EXPORT.read_text()
        for a, b in swaps:
            self.assertIn(a, text)
            text = text.replace(a, b, 1)
        other = self.out / "other.md"
        other.write_text(text)
        code, printed = self.run_cli("read", other, "--out", self.out)
        self.assertEqual(code, 0, printed)
        return json.loads((self.out / "style.json").read_text()), printed

    def test_what_the_export_disagrees_with_itself_about(self):
        style, printed = self.reread(("Every page opens", "Lines in #e66f2, mats in #445231. Every page opens"),
                                     ("### Layout", "```css\n  --radius-xl: 32px;\n```\n\n### Layout"))
        self.assertEqual(style["doubts"], ["`#445231` is used and is not in the colour table",
                                           "`#e66f2` is not a colour; the table has `#e66f27`",
                                           "radii in its CSS and not in its table: 32px"])
        self.assertIn("? `#e66f2`", printed)
        self.staged()
        self.assertIn("`#e66f2` is not a colour", (self.out / "design-source.md").read_text())

    def test_a_font_and_weight_the_scale_states_are_facts(self):
        self.reread(("| display | — | — |", f"| display | {FONT} | 400 |"))
        self.refused("weight 400")
        self.plan["typography"]["h1"].update(weight=None, changes={
            "fontWeight": {"value": 600, "why": "a stronger title"}})
        self.assertEqual(self.staged()["typography"]["h1"]["fontWeight"], 600)
        self.assertIn("a stronger title", (self.out / "design-source.md").read_text())

    def test_a_weight_the_source_font_does_not_have(self):
        self.plan["typography"]["h1"]["weight"] = 700
        self.refused("has weights 400, 600")


class Build(Base):
    def test_text_is_corrected_on_the_worst_ground(self):
        c = self.staged()["colors"]
        for ground in ("background", "surface-container"):
            self.assertGreaterEqual(analyze.contrast(c["on-surface-variant"], c[ground]), 4.5)
        self.assertIn("2.62:1 on surface-container", (self.out / "design-source.md").read_text())

    def test_an_accent_keeps_its_colour_and_gets_a_rule(self):
        self.assertEqual(self.staged()["colors"]["tertiary"], "#e66f27")
        self.assertIn("Don't set text in `tertiary`", (self.out / "DESIGN.md").read_text())

    def test_the_muted_ink_is_not_for_the_inverted_ground(self):
        self.plan["colors"].update({"inverse-surface": "Ink", "inverse-on-surface": "White"})
        self.staged()
        self.assertIn("`on-surface-variant` on `inverse-surface`",
                      (self.out / "DESIGN.md").read_text())

    def test_what_would_disappear_becomes_a_rule(self):
        self.plan["colors"]["outline"] = "Mist"
        self.plan["components"]["button-soft"] = {"backgroundColor": "{colors.surface-container}",
                                                  "textColor": "{colors.on-surface}"}
        self.staged()
        text = (self.out / "DESIGN.md").read_text()
        self.assertIn("Don't place `button-soft` on `surface-container`: 1.0:1", text)
        self.assertNotIn("Don't place `button-primary`", text)
        self.assertIn("Don't draw the edge of a field or an outlined button in `outline`", text)

    def test_a_rule_we_do_not_follow_is_recorded_with_its_reason(self):
        self.plan["departures"] = [{"what": "filled button", "why": "it must be found"}]
        self.staged()
        self.assertIn("filled button: it must be found", (self.out / "design-source.md").read_text())
        del self.plan["departures"][0]["why"]
        self.refused("departures")

    def test_an_ink_that_cannot_be_fixed_is_refused(self):
        self.plan["colors"]["surface-container"] = {"value": "#555555", "why": "test"}
        self.refused("colors.on-surface")

    def test_a_value_of_ours_needs_a_reason(self):
        self.plan["colors"]["error"] = {"value": "#b3261e"}
        self.refused("needs a `why`")

    def record(self):
        self.staged()
        text = (self.out / "design-source.md").read_text()
        changed, _, rest = text.partition("## Rules of the source")
        return changed, rest.partition("## Left out")[2]

    def test_a_source_value_written_as_a_value_is_the_source_s(self):
        # issue 177: the record said `not in the source` and `no role here: Ember` of a colour in use
        self.plan["rounded"]["md"] = {"value": "3px", "why": "as the buttons"}
        for entry in ({"value": "#e66f27", "why": "accent only"}, {"value": "#E66F27", "why": "accent only"},
                      {"value": "#e66f27", "why": "accent only", "from": "Ember"}):
            with self.subTest(entry):
                self.plan["colors"]["tertiary"] = entry
                changed, left = self.record()
                self.assertNotIn("colors.tertiary", changed)
                self.assertNotIn("rounded.md", changed)
                self.assertNotIn("Ember", left)

    def test_a_value_the_source_does_not_have_is_still_said(self):
        self.plan["colors"]["tertiary"] = {"value": "#e66f28", "why": "ours"}
        changed, left = self.record()
        self.assertIn("| `colors.tertiary` | not in the source | #e66f28 | ours |", changed)
        self.assertIn("Ember", left)

    def test_a_moved_colour_names_where_it_started(self):
        self.plan["colors"]["tertiary"] = {"value": "#e66f28", "why": "ours", "from": "Ember"}
        changed, left = self.record()
        self.assertIn("| `colors.tertiary` | #e66f27 | #e66f28 | ours |", changed)
        self.assertNotIn("Ember", left)
        self.plan["colors"]["tertiary"]["from"] = "Embre"
        (self.out / "DESIGN.md").unlink()
        self.refused("`from` names `Embre`")

    def test_a_name_the_source_does_not_have(self):
        self.plan["colors"]["primary"] = "Lagoon"
        self.refused("`Lagoon` is not in the source")

    def test_a_missing_role_is_refused(self):
        del self.plan["colors"]["error"]
        self.refused("colors.error: missing")

    def test_a_brand_term_left_in_the_prose(self):
        for text in ("Zanzibar is calm.", "ZANZIBAR", "Like Pemba Coffee.", "Set in ZZ-Sans."):
            with self.subTest(text):
                self.plan["prose"]["overview"] = text
                self.refused("brand term left")

    def test_a_name_shortened_as_people_shorten_it(self):
        style = {"name": "ORYX AI", "similar": [], "fonts": {"halberd-display-variable": {}}}
        for text in ("The Oryx way", "ORYX", "Halberd Display"):
            self.assertTrue(adopt_style.leaks(text, {**style, "name": "Oryx AI"}, []), text)

    def test_a_one_word_brand_is_not_a_common_word(self):
        self.assertEqual(adopt_style.leaks("a linear easing", {"name": "Linear", "similar": [],
                                                               "fonts": {}}, []), [])

    def test_a_copied_passage(self):
        self.plan["prose"]["layout"] = ("Every page opens with a tall photograph of the island "
                                        "and one short sentence.")
        self.refused("copied from the export")

    def test_a_phantom_google_font(self):
        self.plan["fonts"][FONT]["alternative"] = "Helvetica Neue"
        self.refused("`Helvetica Neue` is not in the Google Fonts catalogue")

    def test_a_weight_the_font_does_not_have(self):
        self.plan["typography"]["h1"]["changes"] = {"fontWeight": {"value": 950, "why": "test"}}
        self.refused("has no weight")

    def test_fonts_nobody_could_look_up(self):
        self.fetch.side_effect = lambda url: (None, "")
        self.assertEqual(self.build()[0], 3)
        self.assertFalse((self.out / "DESIGN.md").exists())
        self.assertEqual(self.build("--fonts-unchecked")[0], 0)
        self.assertIn("Not checked", (self.out / "design-source.md").read_text())

    def test_a_free_font_may_be_kept(self):
        style = json.loads((self.out / "style.json").read_text())
        style["fonts"]["Inter"] = style["fonts"].pop(FONT)
        (self.out / "style.json").write_text(json.dumps(style))
        self.plan["fonts"] = {"Inter": {"use": "Inter"}}
        for level in self.plan["typography"].values():
            level["font"] = "Inter"
        self.assertEqual(self.staged()["typography"]["h1"]["fontFamily"], "Inter")

    def test_two_themes(self):
        """2026-12-31: a product with a light and a dark theme got tokens and a preview for one, and the other's colours were listed as left out."""
        ours = lambda v: {"value": v, "why": "the source has one theme"}  # noqa: E731
        self.assertNotIn("The light theme", self.staged() and (self.out / "DESIGN.md").read_text())
        dark = {"background": "Ink", "surface-container": ours("#2a2422"), "on-surface": "Paper", "on-surface-variant": ours("#5a5452"),
                "primary": "Paper", "on-primary": "Ink", "outline": ours("#4a4442"), "tertiary": "Ember", "on-tertiary": "Ink",
                "error": ours("#ff8a80"), "on-error": "Ink"}
        self.plan["second_theme"] = {"colors": dark}
        got = self.staged()
        source = json.loads((self.out / "style.json").read_text())["colors"]
        self.assertEqual(got["colors"]["background"], source["Paper"]["value"])
        self.assertEqual(got["colors-dark"]["background"], source["Ink"]["value"])
        self.assertEqual(set(got["colors"]), set(got["colors-dark"]))
        for ground in ("background", "surface-container"):
            self.assertGreaterEqual(analyze.contrast(got["colors-dark"]["on-surface-variant"], got["colors-dark"][ground]), 4.5)
        text, page = (self.out / "DESIGN.md").read_text(), (self.out / "preview.html").read_text()
        self.assertIn("### The dark theme (`colors-dark`)", text)
        self.assertIn("In the light theme: Don't", text)
        self.assertIn("`colors-dark.on-surface-variant`", (self.out / "design-source.md").read_text())
        self.assertEqual(page.count('class="theme"'), 2)
        for ground in ("Paper", "Ink"):
            self.assertIn(f"--bg:{source[ground]['value']}", page)

        sys.path.insert(0, str(PARSER.parent))
        import build_registry
        css = build_registry.build_registry(self.out / "DESIGN.md", "x")["items"][0]["cssVars"]
        self.assertEqual(css["dark"]["background"], build_registry.hex_to_hsl(source["Ink"]["value"]))
        self.assertEqual(css["light"]["background"], build_registry.hex_to_hsl(source["Paper"]["value"]))

        self.plan["colors"], self.plan["second_theme"]["colors"] = dark, self.plan["colors"]      # the source is the dark one
        self.assertIn("colors-light", self.staged())
        css = build_registry.build_registry(self.out / "DESIGN.md", "x")["items"][0]["cssVars"]
        self.assertEqual(css["light"]["background"], build_registry.hex_to_hsl(source["Paper"]["value"]))
        self.plan["second_theme"]["colors"] = dark
        self.refused("both grounds are dark")
        self.plan["second_theme"]["colors"] = {k: v for k, v in PLAN["colors"].items() if "tertiary" not in k}
        self.refused("in one only: on-tertiary, tertiary")

    def test_the_variable_file_of_a_free_font_is_that_font(self):
        """2026-12-31: the source said `Inter Variable`, and the free Inter was refused as a brand term."""
        for name in ("Inter Variable", "InterVariable", "Inter Display"):
            with self.subTest(name):
                style = json.loads((self.out / "style.json").read_text())
                style["fonts"] = {name: next(iter(style["fonts"].values()))}
                (self.out / "style.json").write_text(json.dumps(style))
                self.plan["fonts"] = {name: {"use": "Inter"} if "Var" in name else {"use": "Inter", "alternative": "Barlow", "why": "close to it"}}
                for level in self.plan["typography"].values():
                    level["font"] = name
                self.assertEqual(self.staged()["typography"]["h1"]["fontFamily"], "Inter")
                self.assertEqual("kept, it is a free font" in (self.out / "design-source.md").read_text(), "Var" in name)
        self.plan["prose"]["overview"] = "Set in Inter Display."       # the source's own cut is not the free family
        self.refused("Inter Display")
        style["fonts"] = {"Zanzibar Variable": style["fonts"][name]}
        (self.out / "style.json").write_text(json.dumps(style))
        self.plan["fonts"] = {"Zanzibar Variable": {"use": "Zanzibar"}}
        for level in self.plan["typography"].values():
            level["font"] = "Zanzibar Variable"
        self.refused("not in the Google Fonts catalogue")               # the same name is not enough: it must be free

    def test_a_component_with_a_literal_colour(self):
        self.plan["components"]["button-primary"]["backgroundColor"] = "#123456"
        self.refused("neither a token reference")

    def test_an_unreadable_component(self):
        self.plan["components"]["button-primary"]["textColor"] = "{colors.on-surface}"
        self.refused("on its own ground")

    def test_the_preview_draws_the_button_that_was_declared(self):
        self.staged()
        self.assertIn("background:#141414;color:#ffffff", (self.out / "preview.html").read_text())
        self.plan["components"]["button-primary"] = {"textColor": "{colors.on-surface}",
                                                     "rounded": "{rounded.sm}"}
        self.staged()
        self.assertIn("background:transparent;color:#141414;border:1px solid #141414;"
                      "border-radius:3px", (self.out / "preview.html").read_text())

    def test_a_hostile_name_stays_text(self):
        self.plan["name"] = 'X"\ncolors: </title><script>alert(1)</script>'
        self.assertEqual(self.staged()["colors"]["background"], "#f6f4f2")
        self.assertNotIn("<script", (self.out / "preview.html").read_text())

    def test_a_refusal_removes_the_file_staged_before(self):
        self.staged()
        self.plan["colors"]["primary"] = "Lagoon"
        self.refused("Lagoon")


class Accept(Base):
    def accept(self, findings=(), sha=None, said="va bene", *flags):
        review = self.out / "review.json"
        review.write_text(json.dumps({"sha256": sha or adopt_style.digest(self.out),
                                      "findings": list(findings)}))
        return self.run_cli("accept", "--out", self.out, "--workflow", self.workflow,
                            "--review", review, "--user-said", said, *flags)

    def setUp(self):
        super().setUp()
        self.staged()

    def test_reviewed_and_approved(self):
        self.assertEqual(self.accept([{"what": "a note", "blocks": False}])[0], 0)
        self.assertEqual((self.workflow / "DESIGN.md").read_text(),
                         (self.out / "DESIGN.md").read_text())
        record = (self.workflow / "design-source.md").read_text()
        self.assertIn("va bene", record)
        self.assertIn("a note", record)

    def test_what_stops_it(self):
        cases = {"another version": self.accept(sha="0" * 64),
                 "finding is open": self.accept([{"what": "a slogan is left"}]),
                 "--user-said": self.accept(said=" ")}
        for expected, (code, text) in cases.items():
            with self.subTest(expected):
                self.assertEqual(code, 1)
                self.assertIn(expected, text)
        self.assertFalse(self.workflow.exists())

    def test_a_record_edited_after_the_review(self):
        sha = adopt_style.digest(self.out)
        with (self.out / "design-source.md").open("a") as f:
            f.write("one more line")
        self.assertIn("another version", self.accept(sha=sha)[1])

    def test_an_existing_design_is_not_overwritten(self):
        self.workflow.mkdir()
        (self.workflow / "DESIGN.md").write_text("mine")
        self.assertEqual(self.accept()[0], 1)
        self.assertEqual((self.workflow / "DESIGN.md").read_text(), "mine")
        self.assertEqual(self.accept((), None, "sì", "--replace")[0], 0)


class Consumer(unittest.TestCase):
    def test_the_consumer_refuses_an_export_nobody_adapted(self):
        r = subprocess.run([sys.executable, str(PARSER), str(EXPORT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("from-style.md", r.stderr)


if __name__ == "__main__":
    unittest.main()
