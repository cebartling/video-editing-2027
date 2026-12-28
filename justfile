mod maps 'tools/maps'
mod prep 'tools/storyboard-prep'
mod song 'tools/song-edit'
mod video 'tools/ride-video'
mod viewer 'tools/storyboard-viewer'

# List available recipes
default:
    @just --list --list-submodules

# Test and lint every tool
check: maps::test prep::test song::test video::test viewer::test viewer::lint
