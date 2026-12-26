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

    /// Red, blue, red. With a handle of 2, the clips supply 8, 12 and 8 frames.
    private func threeShots(music: URL? = nil) async throws -> ComposedStoryboard {
        try await StoryboardComposer.compose(
            [piece("red", frames: 6), piece("blue", frames: 8), piece("red", frames: 6)], handle: 2, music: music
        )
    }

    /// How red a frame is, from 0 (all blue) to 1 (all red).
    private func redness(_ asset: AVAsset, _ look: AVVideoComposition, atFrame frame: Int) async throws -> Double {
        let generator = AVAssetImageGenerator(asset: asset)
        generator.videoComposition = look
        generator.requestedTimeToleranceBefore = .zero
        generator.requestedTimeToleranceAfter = .zero
        let image = try await generator.image(at: StoryboardComposer.time(frame: frame)).image
        let color = try #require(NSBitmapImageRep(cgImage: image).colorAt(x: 32, y: 18))
        return color.redComponent / (color.redComponent + color.blueComponent)
    }

    private func makeSong(frames: Int) throws -> URL {
        let url = FileManager.default.temporaryDirectory.appending(path: "song-\(UUID().uuidString).wav")
        let format = try #require(AVAudioFormat(standardFormatWithSampleRate: 48000, channels: 1))
        let length = AVAudioFrameCount(Timeline.seconds(frames: frames) * 48000)
        let buffer = try #require(AVAudioPCMBuffer(pcmFormat: format, frameCapacity: length))
        buffer.frameLength = length
        try AVAudioFile(forWriting: url, settings: format.settings).write(from: buffer)
        return url
    }

    @Test func `straight cuts change shots at the planned frames`() async throws {
        let video = try await threeShots()

        #expect(try await video.asset.load(.duration) == StoryboardComposer.time(frame: 20))
        for (frame, isRed) in [(0, true), (5, true), (6, false), (13, false), (14, true), (19, true)] {
            let redness = try await redness(video.asset, video.cuts, atFrame: frame)
            #expect(isRed ? redness > 0.9 : redness < 0.1, "frame \(frame)")
        }
    }

    @Test func `dissolves are centered on the cuts`() async throws {
        let video = try await threeShots()

        for (frame, expected) in [(3, 1.0), (6, 0.5), (8, 0.0), (11, 0.0), (14, 0.5), (16, 1.0)] {
            let redness = try await redness(video.asset, video.dissolves, atFrame: frame)
            #expect(abs(redness - expected) < 0.15, "frame \(frame) is \(redness)")
        }
    }

    @Test func `without a handle, playing uses straight cuts`() async throws {
        let video = try await StoryboardComposer.compose(
            [piece("red", frames: 12), piece("blue", frames: 12)], handle: 0, music: nil
        )

        #expect(try await redness(video.asset, video.dissolves, atFrame: 11) > 0.9)
        #expect(try await redness(video.asset, video.dissolves, atFrame: 12) < 0.1)
    }

    @Test(arguments: [10, 40]) func `music never changes the length of the video`(songFrames: Int) async throws {
        let song = try makeSong(frames: songFrames)
        defer { try? FileManager.default.removeItem(at: song) }
        let video = try await threeShots(music: song)

        #expect(try await video.asset.loadTracks(withMediaType: .audio).count == 1)
        #expect(try await video.asset.load(.duration) == StoryboardComposer.time(frame: 20))
    }

    @Test func `names music that is missing`() async {
        let gone = URL(filePath: "/nowhere/song.m4a")

        await #expect(throws: ComposerError.unreadableMusic("song.m4a")) { try await threeShots(music: gone) }
    }

    @Test func `names a clip without enough frames for its dissolve`() async throws {
        let pieces = try [piece("red", frames: 12), piece("blue", frames: 6)]

        await #expect(throws: ComposerError.tooShort("red.mp4")) {
            try await StoryboardComposer.compose(pieces, handle: 2, music: nil)
        }
    }

    @Test func `names a clip that is missing`() async {
        let gone = StoryboardComposer.Piece(url: URL(filePath: "/nowhere/gone.mp4"), frames: 1)

        await #expect(throws: ComposerError.unreadable("gone.mp4")) {
            try await StoryboardComposer.compose([gone], handle: 0, music: nil)
        }
    }
}
