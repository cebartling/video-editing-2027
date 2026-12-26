import Foundation

public enum Verdict: String, Codable, Sendable {
    case like, dislike
}

/// Why a clip was disliked, which decides what to look for next.
public enum DislikeReason: String, CaseIterable, Codable, Sendable {
    case dull
    case tooSimilar = "too similar"
    case badPicture = "bad picture"
    case wrongMoment = "wrong moment"
}

public struct Opinion: Codable, Equatable, Sendable {
    public var verdict: Verdict
    public var reason: DislikeReason?

    public init(verdict: Verdict, reason: DislikeReason? = nil) {
        self.verdict = verdict
        self.reason = reason
    }
}

/// The creator's answers about a storyboard, keyed by shot id.
public struct Review: Codable, Equatable, Sendable {
    public struct ShotReview: Codable, Equatable, Sendable {
        /// The clip to use, when it is not the planned one.
        public var chosen: String?
        public var note = ""
        /// Opinions keyed by clip id.
        public var opinions: [String: Opinion] = [:]
    }

    public private(set) var shots: [String: ShotReview] = [:]

    public init() {}

    public func chosenClip(for shot: Shot) -> Clip {
        shot.choices.first { $0.id == shots[shot.id]?.chosen } ?? shot.clip
    }

    public func opinion(of clipID: String, in shot: Shot) -> Opinion? {
        shots[shot.id]?.opinions[clipID]
    }

    public func note(for shot: Shot) -> String {
        shots[shot.id]?.note ?? ""
    }

    public mutating func set(_ opinion: Opinion?, of clipID: String, in shot: Shot) {
        shots[shot.id, default: ShotReview()].opinions[clipID] = opinion
    }

    /// Uses a clip for the shot. Picking a clip means liking it.
    public mutating func choose(_ clipID: String, in shot: Shot) {
        guard shot.choices.contains(where: { $0.id == clipID }) else { return }
        shots[shot.id, default: ShotReview()].chosen = clipID == shot.clip.id ? nil : clipID
        set(Opinion(verdict: .like), of: clipID, in: shot)
    }

    public mutating func setNote(_ note: String, for shot: Shot) {
        shots[shot.id, default: ShotReview()].note = note
    }
}

public enum ReviewFileError: Error, LocalizedError {
    case damaged

    public var errorDescription: String? {
        "Its review.json, which holds your answers, is damaged. It has not been changed."
    }
}

/// `review.json`, the only file the viewer writes.
public struct ReviewFile: Sendable {
    private let url: URL

    public init(folder: URL) {
        url = folder.appending(path: "review.json")
    }

    public func load() throws -> Review {
        guard FileManager.default.fileExists(atPath: url.path(percentEncoded: false)) else { return Review() }
        let data = try Data(contentsOf: url)
        do {
            return try JSONDecoder().decode(Review.self, from: data)
        } catch {
            throw ReviewFileError.damaged
        }
    }

    public func save(_ review: Review) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(review).write(to: url, options: .atomic)
    }
}
