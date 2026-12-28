import Foundation
import Observation
import StoryboardCore

/// The state behind the viewer window: which shot is current, and what the creator thinks of it.
@Observable
public final class StoryboardModel {
    public let storyboard: Storyboard
    public let timeline: Timeline
    public private(set) var review: Review
    public private(set) var currentIndex = 0
    public private(set) var saveError: String?
    /// Playing runs through the whole storyboard. Stopped repeats the current shot.
    public var isPlaying = false
    public private(set) var isPaused = false

    private static let fastest = 4.0
    /// The speed when not paused. Negative is backward.
    private var speed = 1.0
    private let save: (Review) throws -> Void

    public init(storyboard: Storyboard, review: Review, save: @escaping (Review) throws -> Void) {
        self.storyboard = storyboard
        self.review = review
        self.save = save
        timeline = Timeline(frames: storyboard.shots.map(\.frames))
    }

    // MARK: - The current shot

    public var currentShot: Shot {
        storyboard.shots[currentIndex]
    }

    public var currentClip: Clip {
        review.chosenClip(for: currentShot)
    }

    public var currentOpinion: Opinion? {
        opinion(ofShot: currentIndex)
    }

    public var note: String {
        get { review.note(for: currentShot) }
        set { update { $0.setNote(newValue, for: currentShot) } }
    }

    // MARK: - The whole storyboard

    /// The clip in use for every shot, in order.
    public var clips: [Clip] {
        storyboard.shots.map(review.chosenClip)
    }

    public var unanswered: Int {
        storyboard.shots.indices.count { opinion(ofShot: $0) == nil }
    }

    public var hasDisliked: Bool {
        storyboard.shots.indices.contains(where: isDisliked)
    }

    /// The opinion of the clip in use for a shot.
    public func opinion(ofShot index: Int) -> Opinion? {
        let shot = storyboard.shots[index]
        return review.opinion(of: review.chosenClip(for: shot).id, in: shot)
    }

    // MARK: - Moving around

    public func go(to index: Int) {
        currentIndex = min(max(index, 0), storyboard.shots.count - 1)
    }

    /// Moves to a shot the creator picked, which always plays forward.
    public func show(_ index: Int) {
        go(to: index)
        play(at: abs(speed))
    }

    public func next() {
        show(currentIndex + 1)
    }

    public func previous() {
        show(currentIndex - 1)
    }

    public func nextDisliked() {
        let count = storyboard.shots.count
        let following = (1 ... count).map { (currentIndex + $0) % count }
        if let index = following.first(where: isDisliked) { show(index) }
    }

    private func isDisliked(_ index: Int) -> Bool {
        opinion(ofShot: index)?.verdict == .dislike
    }

    // MARK: - Speed

    /// 1 is normal speed, negative is backward, and 0 is paused.
    public var rate: Double { isPaused ? 0 : speed }

    public func play(at speed: Double) {
        self.speed = speed
        isPaused = false
    }

    /// Plays forward, and faster each time.
    public func forward() {
        play(at: rate > 0 ? min(rate * 2, Self.fastest) : 1)
    }

    /// Plays backward, and faster each time.
    public func backward() {
        play(at: rate < 0 ? max(rate * 2, -Self.fastest) : -1)
    }

    public func pause() {
        isPaused = true
    }

    public func togglePaused() {
        isPaused.toggle()
    }

    public func togglePlaying() {
        isPlaying.toggle()
        play(at: abs(speed))
    }

    // MARK: - Answering

    public func toggle(_ verdict: Verdict) {
        let opinion = currentOpinion?.verdict == verdict ? nil : Opinion(verdict: verdict)
        update { $0.set(opinion, of: currentClip.id, in: currentShot) }
    }

    public func toggle(_ reason: DislikeReason) {
        let reason = currentOpinion?.reason == reason ? nil : reason
        update { $0.set(Opinion(verdict: .dislike, reason: reason), of: currentClip.id, in: currentShot) }
    }

    /// Uses the clip with this number, counting from 1.
    public func choose(number: Int) {
        guard currentShot.choices.indices.contains(number - 1) else { return }
        update { $0.choose(currentShot.choices[number - 1].id, in: currentShot) }
    }

    private func update(_ change: (inout Review) -> Void) {
        var changed = review
        change(&changed)
        review = changed
        do {
            try save(changed)
            saveError = nil
        } catch {
            saveError = error.localizedDescription
        }
    }
}
