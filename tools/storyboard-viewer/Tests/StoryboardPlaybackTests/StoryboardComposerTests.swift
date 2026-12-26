import AppKit
import AVFoundation
import StoryboardCore
@testable import StoryboardPlayback
import Testing

struct StoryboardComposerTests {
    private func piece(_ name: String, frames: Int) throws -> StoryboardComposer.Piece {
        let url = try #require(Bundle.module.url(forResource: name, withExtension: "mp4", subdirectory: "Fixtures"))
        return StoryboardComposer.Piece(url: url, frames: frames)
    }

    private func isRed(_ asset: AVAsset, atFrame frame: Int) async throws -> Bool {
        let generator = AVAssetImageGenerator(asset: asset)
        generator.requestedTimeToleranceBefore = .zero
        generator.requestedTimeToleranceAfter = .zero
        let image = try await generator.image(at: StoryboardComposer.time(frame: frame)).image
        let color = try #require(NSBitmapImageRep(cgImage: image).colorAt(x: 32, y: 18))
        return color.redComponent > color.blueComponent
    }

    @Test func `joins the clips in order, each at its planned length`() async throws {
        let video = try await StoryboardComposer.compose([
            piece("red", frames: 12), piece("blue", frames: 6), piece("red", frames: 10),
        ])

        #expect(try await video.load(.duration) == StoryboardComposer.time(frame: 28))
        #expect(try await isRed(video, atFrame: 11))
        #expect(try await !isRed(video, atFrame: 12))
        #expect(try await !isRed(video, atFrame: 17))
        #expect(try await isRed(video, atFrame: 18))
    }

    @Test func `names a clip that is shorter than its shot`() async throws {
        let short = try piece("red", frames: 48)

        await #expect(throws: ComposerError.tooShort("red.mp4")) { try await StoryboardComposer.compose([short]) }
    }

    @Test func `names a clip that is missing`() async {
        let gone = StoryboardComposer.Piece(url: URL(filePath: "/nowhere/gone.mp4"), frames: 1)

        await #expect(throws: ComposerError.unreadable("gone.mp4")) { try await StoryboardComposer.compose([gone]) }
    }
}
