# 2. Use SwiftUI if we need a user interface

**Status:** Accepted

## Context

Storyboards were sheets of small snapshots, and the creator found them difficult to understand and read. Reviewing moments in GoPro footage has the same problem: a still does not show what happens in a clip.

## Decision

If the tool needs a user interface, build it in Swift and SwiftUI. The two best uses are reviewing the storyboard and reviewing moments in GoPro footage.

## Consequences

- It must be interactive. The creator says which images they like and which they do not, and the answers decide which clips and photos are used.
- The interface is for review. Editing by hand is not a goal.
- The Python tool and the interface need a shared format. Plain files ([decision 7](0007-plain-files.md)) can fill that role.
- Until there is an interface, storyboards need a more readable form than a sheet of snapshots.
