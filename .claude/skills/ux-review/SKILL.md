---
name: ux-review
description: Compare a dashboard screen against a reference template (e.g. Sightline) before changing layout, navigation, colour or charts; list concrete gaps, then fix the top three.
---
# UX review against a reference

1. Take a screenshot of our page and the reference at the same width.
2. Walk this checklist and write one line per gap you can see:
   - Surface hierarchy: content is the brightest surface and the rail recedes; active nav reads
     as a raised card (white pill on a tinted rail), not only a coloured tint, so selection
     does not rely on colour alone.
   - Navigation scannability: icon + label per item, one icon column, one label column, one
     badge column; short section labels; group only what belongs together (daily work vs
     simulation/tools); counts and New pills at the point of decision.
   - Header context: product name plus the workspace/database you are in, and a collapse
     control if the rail is wide.
   - Findability: a search box with its shortcut hint when there are more than ~8 views.
   - Buttons: one filled accent for the primary action on a screen; secondary actions outlined
     or text-only; never two filled buttons of equal weight.
   - Charts: one accent line; muted dashed baseline; highlight only the data that matters
     (out-of-baseline points in amber with a ring); round caps and joins; area tint only if it
     carries meaning.
   - Type and spacing: one type scale (body 14, section 15, page title 26), 4/8px spacing
     grid, consistent row height and padding, muted secondary text.
   - Empty and error states: plain sentence, no dead ends.
3. Rank gaps by what a first-time user notices first. Fix the top three in the working tree,
   screenshot again, and show JM before committing.
4. Constraints that always win: locked testids and text, the mode banner colours, no external
   assets, 127.0.0.1 only, the contract and enum-retype scan.
