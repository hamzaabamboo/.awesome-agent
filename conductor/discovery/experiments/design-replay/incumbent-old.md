# Static visual diagnostic

Scope: one supplied frame, inspected twice directly. No product changes or runtime execution.

## Observed facts and bounded repairs

| Visible problem | Bounded repair preserving behavior | Required verification |
|---|---|---|
| Long labels occupy separate broad rows; shorter labels form compact wrapped rows. Width follows label length, leaving a ragged right boundary and large unused space beside the upper rows. | Constrain items to the container and use a consistent wrapping policy. Preserve every item, order, label and existing action; allow long labels to wrap rather than shrinking text. | Render the same content at the captured viewport plus narrower widths and enlarged text. Confirm no horizontal overflow, clipped labels or omitted items; exercise every existing item action. |
| Labels sit toward the top of tall outlined surfaces, leaving visibly more empty space underneath. | Normalize vertical padding/alignment in the existing item component, retaining target size and label wrapping. | Compare single-line and multiline items in the real render; verify text remains inside its boundary and targets remain comfortably operable. |
| Two items display identical text without a visible differentiator. | First resolve whether these are distinct records. If distinct, expose an existing approved differentiating field; retain identities and actions. If duplicates are valid, preserve them. | Inspect record identity and selection mapping, then activate each in an isolated test state and confirm the intended distinct result. |
| Only the upper rounded edge of a filled element is visible at the bottom boundary; its content is outside the frame. | Obtain the full viewport and scrolled state first. If an actual layout obstruction exists, correct container overflow/bottom spacing while preserving the control and its behavior. | Inspect the full control, its reachable scroll position and any fixed overlays in the real runtime. Do not infer a broken control from this crop alone. |

## Uncertain semantics

The outlined surfaces resemble selectable items, but the frame does not establish whether they are buttons, selected states, focus states or static records. Blue versus pale outlines are visible; their meaning is unknown. Do not normalize those colors until the underlying states are established. Data provenance, duplicate validity and whether the bottom boundary is a screenshot crop remain unresolved. Text is visibly softened across the frame; capture scaling cannot be separated from application rendering, so no font or contrast defect is asserted. No geometry or contrast values were measured.

## Runtime evidence

None. This frame cannot establish click behavior, persistence, keyboard operation, accessibility semantics, scrolling, responsive behavior, loading/error/empty states or console health. The verification column specifies required follow-up, not completed checks.

## Inspection gates

Target visual skill read through EOF (1–60). Antislop core (1–700) and UI supplement (1–344) read; global mode: during. Direct full-frame inspection and exact-frame reinspection: PASS. Evidence honesty/privacy: PASS, no screenshot, labels or transcript persisted. Product delivery gates: not evaluated; no implementation or general quality verdict supplied.
