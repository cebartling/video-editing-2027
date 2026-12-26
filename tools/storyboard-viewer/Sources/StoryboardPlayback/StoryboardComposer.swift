import AVFoundation
import StoryboardCore

public enum ComposerError: Error, Equatable, LocalizedError {
    case unreadable(String)
    case tooShort(String)

    public var errorDescription: String? {
        switch self {
        case let .unreadable(name): "“\(name)” is missing or is not a video."
        case let .tooShort(name): "“\(name)” is shorter than its shot."
        }
    }
}

/// Joins small clips into one playable video without rendering anything.
public enum StoryboardComposer {
    public struct Piece: Equatable, Sendable {
        public let url: URL
        public let frames: Int

        public init(url: URL, frames: Int) {
            self.url = url
            self.frames = frames
        }
    }

    public static func time(frame: Int) -> CMTime {
        CMTime(value: CMTimeValue(frame * Timeline.frameDuration), timescale: CMTimeScale(Timeline.timescale))
    }

    public static func frame(at time: CMTime) -> Int {
        // Half a frame of slack, so a time just short of a frame counts as that frame.
        Int((time.seconds * Double(Timeline.timescale) / Double(Timeline.frameDuration) + 0.5).rounded(.down))
    }

    public static func compose(_ pieces: [Piece]) async throws -> AVComposition {
        let composition = AVMutableComposition()
        let output = composition.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)
        var start = CMTime.zero
        for piece in pieces {
            let name = piece.url.lastPathComponent
            let asset = AVURLAsset(url: piece.url)
            // A track does not keep its asset alive, and cannot be inserted without it.
            defer { withExtendedLifetime(asset) {} }
            guard let track = try? await asset.loadTracks(withMediaType: .video).first,
                  let available = try? await track.load(.timeRange)
            else { throw ComposerError.unreadable(name) }
            let length = time(frame: piece.frames)
            guard available.duration >= length else { throw ComposerError.tooShort(name) }
            try output?.insertTimeRange(CMTimeRange(start: available.start, duration: length), of: track, at: start)
            start = CMTimeAdd(start, length)
        }
        return composition
    }
}
