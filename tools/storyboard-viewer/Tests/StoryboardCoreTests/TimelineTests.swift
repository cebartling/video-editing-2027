@testable import StoryboardCore
import Testing

struct TimelineTests {
    private let timeline = Timeline(frames: [24, 48, 12])

    @Test func `each shot starts where the last one ended`() {
        #expect((0 ..< 3).map(timeline.startFrame) == [0, 24, 72])
        #expect(timeline.totalFrames == 84)
    }

    @Test(arguments: [(0, 0), (23, 0), (24, 1), (71, 1), (72, 2), (83, 2)])
    func `finds the shot at a frame`(frame: Int, expected: Int) {
        #expect(timeline.shot(atFrame: frame) == expected)
    }

    @Test func `frames outside the video belong to the nearest shot`() {
        #expect(timeline.shot(atFrame: -5) == 0)
        #expect(timeline.shot(atFrame: 500) == 2)
    }

    @Test func `converts frames to seconds at 23.976 frames a second`() {
        #expect(abs(Timeline.seconds(frames: 24) - 1.001) < 0.0001)
    }
}
