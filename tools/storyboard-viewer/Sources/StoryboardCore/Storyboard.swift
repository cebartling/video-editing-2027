import Foundation

public enum ClipKind: String, Codable, Sendable {
    case gopro, drone, phone, photo, card, map
}

/// One small video file that could fill a shot. Photos and maps are video files too.
public struct Clip: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let title: String
    public let kind: ClipKind
    /// Path relative to the storyboard folder.
    public let media: String

    public init(id: String, title: String, kind: ClipKind, media: String) {
        self.id = id
        self.title = title
        self.kind = kind
        self.media = media
    }
}

/// One place in the video: the planned clip, and others that could replace it.
public struct Shot: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let part: String
    public let why: String
    public let caption: String
    public let frames: Int
    public let clip: Clip
    public let alternatives: [Clip]

    public init(
        id: String, part: String, why: String, caption: String, frames: Int, clip: Clip, alternatives: [Clip]
    ) {
        self.id = id
        self.part = part
        self.why = why
        self.caption = caption
        self.frames = frames
        self.clip = clip
        self.alternatives = alternatives
    }

    public var choices: [Clip] {
        [clip] + alternatives
    }
}

/// A run of neighboring shots that tell one part of the story.
public struct Part: Equatable, Sendable {
    public let name: String
    public let shots: Range<Int>

    public init(name: String, shots: Range<Int>) {
        self.name = name
        self.shots = shots
    }
}

public enum StoryboardError: Error, Equatable, LocalizedError {
    case noShots
    case duplicateShot(String)
    case duplicateClip(shot: String, clip: String)
    case emptyShot(String)
    case tooShortToDissolve(String)
    case negativeHandle

    public var errorDescription: String? {
        switch self {
        case .noShots: "The storyboard has no shots."
        case let .duplicateShot(id): "Two shots have the id “\(id)”."
        case let .duplicateClip(shot, clip): "Shot “\(shot)” offers the clip “\(clip)” twice."
        case let .emptyShot(id): "Shot “\(id)” has no length."
        case let .tooShortToDissolve(id): "Shot “\(id)” is too short for its dissolves."
        case .negativeHandle: "The storyboard has a negative handle."
        }
    }
}

public struct Storyboard: Equatable, Sendable {
    public static let fileName = "storyboard.json"

    public let title: String
    /// Never empty.
    public let shots: [Shot]
    /// Extra frames each clip has at every end that meets another shot. A dissolve lasts twice this long.
    public let handle: Int
    /// Path of the song relative to the storyboard folder.
    public let music: String?

    public init(title: String, shots: [Shot], handle: Int = 0, music: String? = nil) throws {
        guard !shots.isEmpty else { throw StoryboardError.noShots }
        guard handle >= 0 else { throw StoryboardError.negativeHandle }
        var shotIDs = Set<String>()
        for shot in shots {
            guard shotIDs.insert(shot.id).inserted else { throw StoryboardError.duplicateShot(shot.id) }
            guard shot.frames > 0 else { throw StoryboardError.emptyShot(shot.id) }
            guard shot.frames >= 2 * handle else { throw StoryboardError.tooShortToDissolve(shot.id) }
            var clipIDs = Set<String>()
            for clip in shot.choices where !clipIDs.insert(clip.id).inserted {
                throw StoryboardError.duplicateClip(shot: shot.id, clip: clip.id)
            }
        }
        self.title = title
        self.shots = shots
        self.handle = handle
        self.music = music
    }

    public init(json: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: json)
        try self.init(title: file.title, shots: file.shots, handle: file.handle ?? 0, music: file.music)
    }

    public init(folder: URL) throws {
        try self.init(json: Data(contentsOf: folder.appending(path: Self.fileName)))
    }

    public var parts: [Part] {
        var parts: [Part] = []
        for (index, shot) in shots.enumerated() {
            if let last = parts.last, last.name == shot.part {
                parts[parts.count - 1] = Part(name: last.name, shots: last.shots.lowerBound ..< index + 1)
            } else {
                parts.append(Part(name: shot.part, shots: index ..< index + 1))
            }
        }
        return parts
    }

    private struct File: Decodable {
        let title: String
        let shots: [Shot]
        /// Missing in storyboards made before dissolves.
        let handle: Int?
        let music: String?
    }
}
