import Foundation
import StoryboardCore
@testable import StoryboardPresentation
import Testing

@MainActor
struct StoryboardModelTests {
    private final class Saver {
        var saved: [Review] = []
        var error: (any Error)?
    }

    private struct DiskFull: LocalizedError {
        var errorDescription: String? { "The disk is full." }
    }

    private let saver = Saver()

    private func makeModel(review: Review = Review()) throws -> StoryboardModel {
        func clip(_ id: String) -> Clip { Clip(id: id, title: id, kind: .gopro, media: "\(id).mp4") }
        let shots = ["one", "two", "three"].map { id in
            Shot(
                id: id, part: "Part", why: "", caption: "", frames: 24,
                clip: clip("\(id)-a"), alternatives: [clip("\(id)-b")]
            )
        }
        return try StoryboardModel(storyboard: Storyboard(title: "Ride", shots: shots), review: review) { [saver] in
            if let error = saver.error { throw error }
            saver.saved.append($0)
        }
    }

    @Test func `opens on the first shot, stopped`() throws {
        let model = try makeModel()

        #expect(model.currentIndex == 0)
        #expect(!model.isPlaying)
    }

    @Test func `next and previous stop at the ends`() throws {
        let model = try makeModel()
        model.previous()
        #expect(model.currentIndex == 0)
        for _ in 0 ..< 5 { model.next() }
        #expect(model.currentIndex == 2)
    }

    @Test func `liking saves and stays on the shot`() throws {
        let model = try makeModel()
        model.toggle(.like)

        #expect(model.currentOpinion?.verdict == .like)
        #expect(model.currentIndex == 0)
        #expect(saver.saved.count == 1)
    }

    @Test func `the same answer twice clears it`() throws {
        let model = try makeModel()
        model.toggle(.dislike)
        model.toggle(.dislike)

        #expect(model.currentOpinion == nil)
    }

    @Test func `answering while playing does not stop playback`() throws {
        let model = try makeModel()
        model.isPlaying = true
        model.toggle(.dislike)

        #expect(model.isPlaying)
    }

    @Test func `a reason marks the clip as disliked`() throws {
        let model = try makeModel()
        model.toggle(.dull)

        #expect(model.currentOpinion == Opinion(verdict: .dislike, reason: .dull))
    }

    @Test func `the same reason twice clears only the reason`() throws {
        let model = try makeModel()
        model.toggle(.dull)
        model.toggle(.dull)

        #expect(model.currentOpinion == Opinion(verdict: .dislike))
    }

    @Test func `choosing by number swaps the clip`() throws {
        let model = try makeModel()
        model.choose(number: 2)
        #expect(model.currentClip.id == "one-b")
        model.choose(number: 9)
        #expect(model.currentClip.id == "one-b")
        #expect(model.clips.map(\.id) == ["one-b", "two-a", "three-a"])
    }

    @Test func `counts the shots that still need an answer`() throws {
        let model = try makeModel()
        #expect(model.unanswered == 3)
        model.toggle(.like)
        #expect(model.unanswered == 2)
    }

    @Test func `jumps to the next disliked shot and wraps around`() throws {
        let model = try makeModel()
        model.toggle(.dislike)
        model.go(to: 2)
        model.toggle(.dislike)

        model.nextDisliked()
        #expect(model.currentIndex == 0)
        model.nextDisliked()
        #expect(model.currentIndex == 2)
    }

    @Test func `keeps an earlier review`() throws {
        let first = try makeModel()
        first.choose(number: 2)

        #expect(try makeModel(review: first.review).currentClip.id == "one-b")
    }

    @Test func `says when an answer could not be saved`() throws {
        let model = try makeModel()
        saver.error = DiskFull()
        model.toggle(.like)
        #expect(model.saveError == "The disk is full.")

        saver.error = nil
        model.toggle(.like)
        #expect(model.saveError == nil)
    }

    @Test func `saves a note`() throws {
        let model = try makeModel()
        model.note = "Longer"

        #expect(model.note == "Longer")
        #expect(saver.saved.count == 1)
        model.next()
        #expect(model.note.isEmpty)
    }

    // MARK: - Speed

    @Test func `forward goes faster each time, up to four times`() throws {
        let model = try makeModel()
        #expect(model.rate == 1)
        model.forward()
        #expect(model.rate == 2)
        model.forward()
        model.forward()
        #expect(model.rate == 4)
    }

    @Test func `backward starts at normal speed and goes faster each time`() throws {
        let model = try makeModel()
        model.forward()
        model.backward()
        #expect(model.rate == -1)
        model.backward()
        #expect(model.rate == -2)
        model.forward()
        #expect(model.rate == 1)
    }

    @Test func `half speed goes back to normal speed`() throws {
        let model = try makeModel()
        model.play(at: 0.5)
        #expect(model.rate == 0.5)
        model.forward()
        #expect(model.rate == 1)
        model.play(at: -0.5)
        model.backward()
        #expect(model.rate == -1)
    }

    @Test func `pausing keeps the speed, and forward from a pause is normal speed`() throws {
        let model = try makeModel()
        model.forward()
        model.togglePaused()
        #expect(model.rate == 0)
        model.togglePaused()
        #expect(model.rate == 2)
        model.pause()
        model.forward()
        #expect(model.rate == 1)
    }

    @Test func `another shot plays forward at the speed in use`() throws {
        let model = try makeModel()
        model.play(at: -2)
        model.pause()
        model.next()

        #expect(model.currentIndex == 1)
        #expect(model.rate == 2)
    }

    @Test func `play all goes forward and keeps the speed`() throws {
        let model = try makeModel()
        model.play(at: -2)
        model.togglePlaying()
        #expect(model.isPlaying)
        #expect(model.rate == 2)
        model.togglePlaying()
        #expect(!model.isPlaying)
        #expect(model.rate == 2)
    }
}
