# 5. The animated map carries the story

**Status:** Accepted

## Context

Maps began as a way to cover missing footage. The creator called them the biggest takeaway from Day 1, and every later day was built around them.

## Decision

Build each video around an animated map. The active route is always orange with a white outline, and earlier days are faded. Ask before changing this look.

## Consequences

- Map style belongs in one shared file, not in each day's scripts.
- Map settings (area, callouts, labels, timing) need to be separate from the drawing code.
