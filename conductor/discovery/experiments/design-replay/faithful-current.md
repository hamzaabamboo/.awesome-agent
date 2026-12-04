# Faithful visual diagnostic

## Source observation

- The original screenshot shows four large form chips with dark blue-violet outlines and five smaller chips with pale gray-lavender outlines. This is a visible difference; the screenshot and supplied task do not define whether it represents an intended state distinction or a styling inconsistency.
- Text labels in both groups appear above the vertical midpoint of their chip boundaries by approximately 10–12 px.
- The screenshot preserves the existing chip labels and arrangement. No identities, options, or state cues should be removed or remapped based on this image alone.

## Bounded repair and verification

- Inspect the owning chip styles and current state mapping before changing anything. Do not infer target outline colors from the screenshot alone or collapse distinct state styling without an authoritative palette/state definition.
- Bound any repair to the outline style only if the source establishes one shared treatment, and to vertical alignment only if the rendered label boxes confirm the visible offset. Preserve each existing option, identity, and state cue.
- Verify in the real application at the screenshot's viewport and the same data/state: compare each chip outline against its defined state treatment; measure each label's bounding-box center against its chip's inner vertical center; confirm all existing chip labels, options, and state differences remain present and usable.
- Runtime verification was not performed for this diagnostic. No app/service/browser was started, and no implementation change was made. A still image cannot establish runtime behavior or the intended palette/state model.
