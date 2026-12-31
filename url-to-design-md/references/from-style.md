# From a Refero style to our DESIGN.md

[Refero Styles](https://styles.refero.design) publishes a DESIGN.md for real websites. It is a good
starting point and a bad finished file: it carries a real brand, often fonts nobody here may use, no
token block, and values that are partly an interpretation. This entrance turns it into ours.

| Who | Decides |
|---|---|
| The user | which style, and one approval at the end (fonts included) |
| The agent | the mapping, the contrast, removing the brand |
| A second agent | whether the result holds; what it doubts and cannot settle goes to the user |

## 1. The user picks the style and downloads it

Never pick for them. If they ask for ideas, propose two or three directions and let them browse.

Ask for the file from the page's **Download DESIGN.md** button. Do not fetch the page or its content
with a script: Refero's [terms](https://doc.refero.design/legal/terms-of-use) (12 November 2026,
read 2026-12-28) forbid automated extraction outside its download features, and its `robots.txt`
turns AI crawlers away. Its MCP server is the automated way in, on a paid plan: use it only when the
user already has it connected.

The export may be used for design work but not redistributed, so it never reaches a commit. `read`
puts it in a folder that ignores itself; leave no other copy in the repository.

```bash
python3 url-to-design-md/scripts/adopt_style.py read <download.md> --out .workflow/design-source/style
```

It also prints, with a `?`, what the export disagrees with itself about: a malformed colour, one
missing from the table, radii that only its CSS knows. They land in the record by themselves; decide
the ones you use.

Exit `2` means the file is not an export, or its format changed. Say so; do not map it by eye.

## 2. Decide what each value becomes: `adopt.json`

Read `style.json` for the facts and `export.md` for the prose. Write `adopt.json` in the same folder.
Every entry is either **a name from the source** or **`{"value", "why"}`**. There is no third form,
so nothing of ours can pass for something that was read.

```json
{
  "name": "The project's name",
  "source_url": "the style's page",
  "brand_terms": ["product names", "the site's domain", "slogans"],
  "colors": {
    "background": "Paper", "surface-container": "Mist", "on-surface": "Ink",
    "on-surface-variant": "Ash", "primary": "Ink", "on-primary": "White", "outline": "Ash",
    "error": {"value": "#b3261e", "why": "the source has no error colour"}, "on-error": "White"
  },
  "fonts": {"Brand Sans": {"use": "Barlow", "alternative": "Inter", "why": "how they differ"}},
  "typography": {
    "h1": {"step": "display", "font": "Brand Sans", "weight": 400},
    "body-md": {"step": "body", "font": "Brand Sans", "weight": 400,
                "changes": {"lineHeight": {"value": "1.5", "why": "running text"}}}
  },
  "rounded": {"sm": "buttons", "lg": "cards"},
  "components": {"button-primary": {"backgroundColor": "{colors.primary}",
                                    "textColor": "{colors.on-primary}", "padding": "12px 20px"}},
  "contradictions": [{"what": "…", "decision": "…"}],
  "departures": [{"what": "a rule of the source we do not follow", "why": "…"}],
  "prose": {"overview": "", "layout": "", "elevation": "", "shapes": "", "components": "",
            "do": [""], "dont": [""]}
}
```

- **Colours**: the nine roles above are required. `secondary`, `tertiary` and `inverse-surface` are
  optional and come with their ink. `{"value", "why", "from": "Ash"}` records a source colour you moved.
  A value the source already has counts as the source's, by name or by hex: it is no change.
- **Two themes**: when the product has a light and a dark one (ask, if nobody has said), add `"second_theme": {"colors": {…}}` with the same roles. An export describes one
  theme: take from it what it has for the other, and give the rest as `{"value", "why"}`. `build` corrects the contrast of each, writes the second as `colors-light` or
  `colors-dark`, and shows both in the preview. Without it, `design-md-to-app` derives the other theme by a rule and nobody has approved it.
- **Components**: declare at least `button-primary` and `card`; the preview draws the buttons you
  declare, on the card and on the page. A button with no `backgroundColor` is an outlined one.
- **A colour that changes job** (a divider's brown used for muted text) is a departure: record it.
- **Contrast**: do not fix it by hand. `build` moves an ink's lightness until it reads at 4.5:1 on
  every ground it can land on, and writes down the change.
- **Fonts**: one recommended and one alternative, both on Google Fonts, for each font you replace.
  A source font that is free already is kept with `{"use": "Inter"}`, also when the source calls it `Inter Variable`.
  Prefer the pairs in `design-md-to-app/references/fonts.md`. The export's own suggestions are not
  safe: for Superlative they include Söhne and Helvetica Neue, which are commercial.
- **Text larger than a heading**: a landing page does it and our scale cannot, because the next skill
  maps levels by size. `build` refuses it: drop one of the two and record the departure.
- **Weight**: leave it out when the scale states it; changing it goes in `changes.fontWeight`.
- **Type**: a font's sizes and line heights are independent lists in the export, not pairs. Take the
  step from the scale and check it against the prose.
- **Prose**: write it for this project. The name, the products, the photographs and the similar
  brands all stay behind. Describe the principle, not the source's page.
- **Contradictions**: exports have them. Compare the tables, the prose, the do's and don'ts and the
  prompt examples; name each one and what you decided. `design-source.md` is not read by anyone
  downstream, so a decision a builder must follow also goes into `do` or `dont`.
- **Departures**: the export's rules are part of the style. A component or a rule of ours that goes
  against one (a filled button where the source wants outlines) is recorded here with its reason.

## 3. Build

```bash
python3 url-to-design-md/scripts/adopt_style.py build .workflow/design-source/style/adopt.json \
  --out .workflow/design-source/style
```

It stages `DESIGN.md`, `design-source.md` and `preview.html`, or lists every reason it refused. Exit
`3` means Google Fonts could not be reached: retry; `--fonts-unchecked` goes on and says so in the
record.

The brand check finds the terms it was given. `brand_terms` is yours to fill from the prose; a
product name you leave out is a product name it cannot see.

## 4. A second agent reviews it

Start a fresh subagent. Give it `export.md`, the staged `DESIGN.md` and `design-source.md`, and not
your reasoning. Ask it for:

1. anything of the brand still there: names, products, slogans, a recognisable description;
2. a value, component or rule that goes against the export and is not recorded;
3. a contradiction of the export that nobody named;
4. a role mapped to a colour the export uses for something else;
5. rules that cannot all be followed.

It writes `review.json` in the same folder: `{"sha256": "<the one build printed>", "findings":
[{"what": "…", "blocks": true}]}`, with an empty list when it found nothing. Give it that hash; it
covers `DESIGN.md` and `design-source.md` together. A finding **blocks** when the brand is
recognisable, when a source rule is broken without a record, or when the DESIGN.md would mislead
whoever builds from it. The rest are notes, and end up in the record. Fix what blocks, rebuild, and have **that** version reviewed: the hash changes.
When the two of you disagree and the look would visibly change, it is the user's question.

## 5. The user approves, once

Look at `preview.html` yourself first, at 1440 and 390. Then show it to the user, with the changes in
a few lines: the fonts recommended and the alternative, the colours that moved, anything the source
did not have. One question, not one per value. If they prefer the alternative font, swap it in
`adopt.json` and go back to step 3.

```bash
python3 url-to-design-md/scripts/adopt_style.py accept --out .workflow/design-source/style \
  --workflow .workflow --review .workflow/design-source/style/review.json --user-said "<their words>"
```

**Nobody there to answer?** Stop with the file staged and say what is waiting. Never write the
user's words for them.

Then hand over as in SKILL.md step 6.
