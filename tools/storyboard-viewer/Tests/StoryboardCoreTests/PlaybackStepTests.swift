@testable import StoryboardCore
import Testing

struct PlaybackStepTests {
    private let timeline = Timeline(frames: [24, 48, 12])

    private func step(frame: Int, shot: Int, isPlaying: Bool, speed: Double = 1) -> PlaybackStep {
        timeline.step(atFrame: frame, currentShot: shot, isPlaying: isPlaying, speed: speed)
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

    @Test func `repeating faster turns back sooner, because it skips frames`() {
        #expect(step(frame: 67, shot: 1, isPlaying: false, speed: 4) == .show(1))
        #expect(step(frame: 68, shot: 1, isPlaying: false, speed: 4) == .restart)
    }

    @Test func `repeating backward turns back at the start`() {
        #expect(step(frame: 71, shot: 1, isPlaying: false, speed: -1) == .show(1))
        #expect(step(frame: 25, shot: 1, isPlaying: false, speed: -1) == .show(1))
        #expect(step(frame: 24, shot: 1, isPlaying: false, speed: -1) == .restart)
    }

    @Test func `playing backward stops at the start of the video`() {
        #expect(step(frame: 23, shot: 1, isPlaying: true, speed: -1) == .show(0))
        #expect(step(frame: 83, shot: 2, isPlaying: true, speed: -1) == .show(2))
        #expect(step(frame: 0, shot: 0, isPlaying: true, speed: -1) == .finish)
    }

    @Test func `a repeat begins at the end when playing backward`() {
        #expect(timeline.repeatFrame(ofShot: 1, speed: 2) == 24)
        #expect(timeline.repeatFrame(ofShot: 1, speed: -2) == 71)
        #expect(timeline.repeatFrame(ofShot: 2, speed: -1) == 83)
    }
}
