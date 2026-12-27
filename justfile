mod maps 'tools/maps'
mod prep 'tools/storyboard-prep'
mod viewer 'tools/storyboard-viewer'

# List available recipes
default:
    @just --list --list-submodules

# Test and lint every tool
check: maps::test prep::test viewer::test viewer::lint
