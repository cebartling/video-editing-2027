import AVFoundation
import StoryboardCore

public enum ComposerError: Error, Equatable, LocalizedError {
    case unreadable(String)
    case tooShort(String)
    case unreadableMusic(String)

    public var errorDescription: String? {
        switch self {
        case let .unreadable(name): "“\(name)” is missing or is not a video."
        case let .tooShort(name): "“\(name)” is shorter than its shot."
        case let .unreadableMusic(name): "The music “\(name)” is missing or is not a sound file."
        }
    }
}

/// A playable storyboard, and the two ways to look at it.
public struct ComposedStoryboard {
    public let asset: AVComposition
    /// Every shot starts and ends cleanly, for repeating one shot.
    public let cuts: AVVideoComposition
    /// Neighboring shots blend into each other, like the finished video.
    public let dissolves: AVVideoComposition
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

    /// Each clip needs `handle` extra frames at every end that meets another clip.
    public static func compose(_ pieces: [Piece], handle: Int, music: URL?) async throws -> ComposedStoryboard {
        let composition = AVMutableComposition()
        // Neighbors overlap during a dissolve, so they take turns on two tracks.
        let tracks = try (0 ..< 2).map { _ in try addTrack(.video, to: composition) }
        let timeline = Timeline(frames: pieces.map(\.frames))
        for (index, piece) in pieces.enumerated() {
            let before = index > 0 ? handle : 0
            let after = index < pieces.count - 1 ? handle : 0
            try await insert(
                piece.url, frames: before + piece.frames + after,
                into: tracks[index % 2], at: time(frame: timeline.startFrame(ofShot: index) - before)
            )
        }
        if let music {
            try await insert(music: music, upTo: time(frame: timeline.totalFrames), into: composition)
        }

        let size = try await tracks[0].load(.naturalSize)
        let trackIDs = pieces.indices.map { tracks[$0 % 2].trackID }
        return ComposedStoryboard(
            asset: composition,
            cuts: look(size, instructions(timeline, trackIDs: trackIDs, handle: 0)),
            dissolves: look(size, instructions(timeline, trackIDs: trackIDs, handle: handle))
        )
    }

    // MARK: - Tracks

    private static func addTrack(
        _ type: AVMediaType, to composition: AVMutableComposition
    ) throws -> AVMutableCompositionTrack {
        guard let track = composition.addMutableTrack(
            withMediaType: type, preferredTrackID: kCMPersistentTrackID_Invalid
        ) else { throw AVError(.unknown) }
        return track
    }

    private static func insert(
        _ url: URL, frames: Int, into output: AVMutableCompositionTrack, at start: CMTime
    ) async throws {
        let asset = AVURLAsset(url: url)
        // A track does not keep its asset alive, and cannot be inserted without it.
        defer { withExtendedLifetime(asset) {} }
        guard let track = try? await asset.loadTracks(withMediaType: .video).first,
              let available = try? await track.load(.timeRange)
        else { throw ComposerError.unreadable(url.lastPathComponent) }
        let length = time(frame: frames)
        guard available.duration >= length else { throw ComposerError.tooShort(url.lastPathComponent) }
        try output.insertTimeRange(CMTimeRange(start: available.start, duration: length), of: track, at: start)
    }

    private static func insert(
        music url: URL, upTo end: CMTime, into composition: AVMutableComposition
    ) async throws {
        let asset = AVURLAsset(url: url)
        defer { withExtendedLifetime(asset) {} }
        guard let track = try? await asset.loadTracks(withMediaType: .audio).first,
              let available = try? await track.load(.timeRange)
        else { throw ComposerError.unreadableMusic(url.lastPathComponent) }
        let length = min(available.duration, end)
        try addTrack(.audio, to: composition)
            .insertTimeRange(CMTimeRange(start: available.start, duration: length), of: track, at: .zero)
    }

    // MARK: - Cuts and dissolves

    private static func look(
        _ size: CGSize, _ instructions: [AVVideoCompositionInstruction]
    ) -> AVVideoComposition {
        AVVideoComposition(configuration: .init(
            frameDuration: time(frame: 1), instructions: instructions, renderSize: size
        ))
    }

    /// One instruction for each stretch showing a single shot, and one for each dissolve between them.
    private static func instructions(
        _ timeline: Timeline, trackIDs: [CMPersistentTrackID], handle: Int
    ) -> [AVVideoCompositionInstruction] {
        var result: [AVVideoCompositionInstruction] = []
        func add(_ frames: Range<Int>, _ layers: [AVVideoCompositionLayerInstruction]) {
            guard !frames.isEmpty else { return }
            result.append(AVVideoCompositionInstruction(
                configuration: .init(layerInstructions: layers, timeRange: timeRange(frames))
            ))
        }

        var shown = 0
        for index in trackIDs.indices.dropLast() {
            let cut = timeline.startFrame(ofShot: index + 1)
            let dissolve = cut - handle ..< cut + handle
            add(shown ..< dissolve.lowerBound, [layer(trackIDs[index])])
            add(dissolve, [layer(trackIDs[index], fadingOutOver: dissolve), layer(trackIDs[index + 1])])
            shown = dissolve.upperBound
        }
        if let last = trackIDs.last { add(shown ..< timeline.totalFrames, [layer(last)]) }
        return result
    }

    private static func layer(
        _ trackID: CMPersistentTrackID, fadingOutOver frames: Range<Int>? = nil
    ) -> AVVideoCompositionLayerInstruction {
        var configuration = AVVideoCompositionLayerInstruction.Configuration(trackID: trackID)
        if let frames, !frames.isEmpty {
            configuration.addOpacityRamp(.init(timeRange: timeRange(frames), start: 1, end: 0))
        }
        return AVVideoCompositionLayerInstruction(configuration: configuration)
    }

    private static func timeRange(_ frames: Range<Int>) -> CMTimeRange {
        CMTimeRange(start: time(frame: frames.lowerBound), end: time(frame: frames.upperBound))
    }
}
