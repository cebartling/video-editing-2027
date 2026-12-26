# 1. Start with Python

**Status:** Accepted

## Context

[#1](https://github.com/cebartling/video-editing-2027/issues/1) planned a Swift library with a command-line tool. All five trip videos were made with Python and ffmpeg instead, and those scripts work.

## Decision

Build the tool in Python. Switch to Swift when performance becomes an issue.

## Consequences

- The working scripts can be the starting point.
- This replaces the Swift library in #1.
- Render times need to be recorded, so that a switch is based on measurements.
- The limit that would trigger a switch has not been set.
