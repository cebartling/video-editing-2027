import AppKit
import StoryboardCore
import StoryboardPresentation
@testable import StoryboardViewer
import SwiftUI
import Testing

@MainActor
struct ShotStripTests {
    /// Three equal shots, 100 points each.
    private func makePlayer() throws -> StoryboardPlayer {
        let shots = ["one", "two", "three"].map { id in
            Shot(
                id: id, part: "", why: "", caption: "", frames: 100,
                clip: Clip(id: id, title: id, kind: .gopro, media: "missing.mp4"), alternatives: []
            )
        }
        let model = try StoryboardModel(storyboard: Storyboard(title: "Ride", shots: shots), review: Review()) { _ in }
        return StoryboardPlayer(model: model, folder: FileManager.default.temporaryDirectory)
    }

    /// How many points of each shot are filled in, from top to bottom through its middle.
    private func heights(_ player: StoryboardPlayer) throws -> [Int] {
        let renderer = ImageRenderer(content: ShotStrip(player: player).frame(width: 300))
        let image = try NSBitmapImageRep(cgImage: #require(renderer.cgImage))
        return [50, 150, 250].map { column in
            (0 ..< image.pixelsHigh).count { (image.colorAt(x: column, y: $0)?.alphaComponent ?? 0) > 0.5 }
        }
    }

    @Test func `the current shot is bigger than the others`() throws {
        let player = try makePlayer()
        player.model.go(to: 1)
        let heights = try heights(player)

        #expect(heights[0] == heights[2])
        #expect(heights[0] > 0)
        #expect(heights[1] >= heights[0] + 8)
    }
}
