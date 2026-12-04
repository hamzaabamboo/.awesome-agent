# Visual diagnostic

Scope: one supplied still, inspected directly in memory. No product edits or runtime actions.
Skill coverage: look-at-the-screen 1–63; antislop core 1–700; antislop-ui 1–344. Saved mode: during. No conditional performance or production-page reference triggered.

## Observed facts and bounded repairs

- The repeated outlined elements contain text labels, not separate annotations. Their dark interiors and rounded boundaries remain distinct from the black page. Four upper outlines are blue; the lower outlines are pale lavender. Label lengths produce different element widths. Preserve those colors, labels, order and individual identities until their meanings are established.
- The lower three-element row reaches almost to the right image boundary, while its left inset is visibly larger. This creates an uneven outer gutter. Repair only if the image represents the actual viewport: give the wrapping container consistent inline padding and constrain children to its available width, allowing wrapping without shortening labels. Verify the same populated state at the original viewport, then narrower widths and enlarged text; inspect both gutters, wrapping, full borders and label readability. Confirm every original element remains independently operable.
- Only the rounded top strip of a lavender filled element appears at the bottom; its label and full boundary are outside the frame. This prevents evaluating that element. Establish whether the source is cropped or the viewport is scrollable before changing layout. If runtime content is actually obscured, repair the scroll container or bottom inset while preserving its action. Verify by scrolling to the final element and viewing its full label, boundary and focus state, including any fixed footer or keyboard overlap.

## Uncertain semantics

The border colors could communicate selection, category or another state. Similar appearance alone does not justify merging elements, reducing their prominence or removing outlines. Repeated text does not establish duplicate records. The image does not establish whether visible labels are test data, production content or user-created names. No content deletion, renaming or state-color normalization is warranted.

## Runtime evidence

None collected: this assignment permits only still-image inspection. No demonstrated interaction, persistence, focus, scrolling, responsive behavior or measured contrast. Apparent edge crowding and bottom truncation require the checks above before being classified as runtime defects. No overall quality or accessibility verdict, exact geometry, contrast ratio or completion claim.

Gate result: image diagnosis complete; UI delivery gates remain outside this diagnostic scope and are not reported as passing.
