mod descent 'tools/descent'
mod prep 'tools/storyboard-prep'
mod viewer 'tools/storyboard-viewer'

# List available recipes
default:
    @just --list --list-submodules

# Test and lint every tool
check: descent::test prep::test viewer::test viewer::lint
