import AVFoundation
import StoryboardCore
import StoryboardPlayback
import StoryboardPresentation
@testable import StoryboardViewer
import Testing

@MainActor
struct StoryboardPlayerTests {
    private let player: StoryboardPlayer

    init() async throws {
        let shot = Shot(
            id: "one", part: "Part", why: "", caption: "", frames: 12,
            clip: Clip(id: "one", title: "One", kind: .gopro, media: "red.mp4"), alternatives: []
        )
        let model = try StoryboardModel(storyboard: Storyboard(title: "Ride", shots: [shot]), review: Review()) { _ in }
        let fixtures = URL(filePath: #filePath).deletingLastPathComponent()
            .appending(path: "../StoryboardPlaybackTests/Fixtures").standardizedFileURL
        player = StoryboardPlayer(model: model, folder: fixtures)
        await player.reload()
        try #require(player.error == nil)
        try await Task.sleep(for: .seconds(0.6))
    }

    private var time: CMTime { player.avPlayer.currentTime() }

    /// The playhead has to be exactly on a frame, or the next step may show the same picture again.
    private func isOnFrame(_ frame: Int) -> Bool {
        time == StoryboardComposer.time(frame: frame)
    }

    @Test func `pausing settles on a frame, and each step moves by one`() async throws {
        player.changeSpeed(player.model.pause)
        try await Task.sleep(for: .seconds(0.3))
        let frame = StoryboardComposer.frame(at: time)
        #expect(isOnFrame(frame))

        let step = frame < 11 ? 1 : -1
        player.step(by: step)
        try await Task.sleep(for: .seconds(0.3))
        #expect(isOnFrame(frame + step))
    }

    @Test func `playing backward keeps repeating the shot`() async throws {
        player.changeSpeed(player.model.backward)
        for _ in 0 ..< 5 {
            try await Task.sleep(for: .seconds(0.4))
            #expect((0 ... 12).contains(StoryboardComposer.frame(at: time)))
        }
        #expect(player.avPlayer.rate == -1)
    }
}
