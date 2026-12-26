# 6. Take heights from USGS

**Status:** Accepted

## Context

The bike computer estimates height from air pressure. It drifted by up to about 90 m in a day, enough to make captions wrong.

## Decision

Use USGS elevation data for every height, climb and descent shown in a video or post. Do not use the bike computer's heights.

## Consequences

- Totals will not match the ones on the bike computer.
- Terrain has to be downloaded for each new area. Ask first, request a padded area, and never send the track.
