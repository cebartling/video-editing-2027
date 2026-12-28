mod maps 'tools/maps'
mod marker 'tools/footage-marker'
mod prep 'tools/storyboard-prep'
mod song 'tools/song-edit'
mod survey 'tools/ride-survey'
mod video 'tools/ride-video'
mod viewer 'tools/storyboard-viewer'

# List available recipes
default:
    @just --list --list-submodules

# Test and lint every tool
check: maps::test marker::test marker::lint prep::test song::test survey::test video::test viewer::test viewer::lint
