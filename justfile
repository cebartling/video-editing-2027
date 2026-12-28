mod maps 'tools/maps'
mod prep 'tools/storyboard-prep'
mod song 'tools/song-edit'
mod vertical 'tools/vertical-video'
mod viewer 'tools/storyboard-viewer'

# List available recipes
default:
    @just --list --list-submodules

# Test and lint every tool
check: maps::test prep::test song::test vertical::test viewer::test viewer::lint
