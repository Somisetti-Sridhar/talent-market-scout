# Market brief presentation

The reader is a customer success manager assessing a hiring market. The report should separate observed evidence, recommendations and coverage limits at a glance.

- Palette: canvas #F0F4F7, paper #FFFFFF, ink #173246, teal #176C70, blue #365EC9, amber #986019. Teal identifies measured skills; amber marks limited evidence.
- Type: Segoe UI Variable / Segoe UI for readable Windows-native body text and report titles; tabular numerals for comparable values. Body measure stays below 75 characters where practical.
- Layout: a single report with a contextual headline, four-column fact strip, a wide skills column beside compensation, full-width findings, then expandable searchable evidence. Input collapses after a result is ready.

```text
Application title                         Open saved brief
Search request / collapsed edit controls
Role and location                         Downloads / print
Relevant postings | Median pay | Pay coverage | Recent activity
Skills with counts and bars               Compensation & outlook
Findings + confidence + supporting sources
Searchable original postings / expandable run notes
```

Review: avoid a grid of identical dashboard cards or decorative labels. The fact strip is justified by four comparable sample measures; skill bars encode actual posting shares, not decoration. Keep caveats next to salary figures instead of burying them in notes. Render structured JSON directly with DOM text nodes, never injected model HTML. Markdown remains a download format.

Interactions: edit request, collapse sections, filter sources, inspect evidence per finding, restore the last completed report in this tab, import an existing JSON brief locally and print a clean report. Keyboard focus, mobile wrapping, missing salary and empty samples are part of the layout.
