@testable import StoryboardCore
import Testing

struct PlaybackStepTests {
    private let timeline = Timeline(frames: [24, 48, 12])

    private func step(frame: Int, shot: Int, isPlaying: Bool) -> PlaybackStep {
        timeline.step(atFrame: frame, currentShot: shot, isPlaying: isPlaying)
    }

    @Test func `playing moves on to the next shot`() {
        #expect(step(frame: 23, shot: 0, isPlaying: true) == .show(0))
        #expect(step(frame: 24, shot: 0, isPlaying: true) == .show(1))
    }

    @Test func `playing stops at the end of the video`() {
        #expect(step(frame: 83, shot: 2, isPlaying: true) == .finish)
    }

    @Test func `stopped repeats the current shot`() {
        #expect(step(frame: 70, shot: 1, isPlaying: false) == .show(1))
        #expect(step(frame: 71, shot: 1, isPlaying: false) == .restart)
        #expect(step(frame: 83, shot: 2, isPlaying: false) == .restart)
        #expect(step(frame: 3, shot: 1, isPlaying: false) == .restart)
    }

    @Test func `play starts a little before the shot`() {
        #expect(timeline.leadInFrame(forShot: 2) == 24)
        #expect(timeline.leadInFrame(forShot: 1) == 0)
    }
}
