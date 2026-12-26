# 7. Keep plain files, and never change the source

**Status:** Accepted

## Context

Changes were easy because each step left files the next one could read. Footage cannot be recorded again.

## Decision

Never modify source footage. Every step reads and writes plain files, such as JSON shot lists and beat lists, in one working folder per ride. Keep those folders after a video is finished.

## Consequences

- One shot can change without redoing the rest.
- The complete trip video can reuse each day's work.
- Working folders take a lot of disk space.
- They hold exact locations, so they stay out of this public repository.
