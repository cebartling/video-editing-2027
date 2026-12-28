import Foundation

/// One recording, counted in frames so that marks are exact.
public struct Recording: Decodable, Equatable, Identifiable, Sendable {
    public let id: String
    /// The small copy to play, relative to the footage folder.
    public let media: String
    public let frames: Int
    /// A frame lasts `frameDuration / timescale` seconds.
    public let frameDuration: Int
    public let timescale: Int

    private enum CodingKeys: String, CodingKey {
        case id, media, frames, timescale
        case frameDuration = "frame_duration"
    }

    public init(id: String, media: String, frames: Int, frameDuration: Int = 1001, timescale: Int = 24000) {
        self.id = id
        self.media = media
        self.frames = frames
        self.frameDuration = frameDuration
        self.timescale = timescale
    }

    public var framesPerSecond: Int {
        Int((Double(timescale) / Double(frameDuration)).rounded())
    }

    public func seconds(atFrame frame: Int) -> Double {
        Double(frame * frameDuration) / Double(timescale)
    }

    public func frame(atSeconds seconds: Double) -> Int {
        Int((seconds * Double(timescale) / Double(frameDuration)).rounded())
    }

    /// Minutes, seconds and hundredths, such as 1:10.15.
    public func clock(atFrame frame: Int) -> String {
        let hundredths = Int((seconds(atFrame: frame) * 100).rounded(.down))
        return String(format: "%d:%02d.%02d", hundredths / 6000, hundredths / 100 % 60, hundredths % 100)
    }
}

public enum FootageError: Error, Equatable, LocalizedError {
    case empty

    public var errorDescription: String? {
        "Its footage.json has no recordings."
    }
}

/// `footage.json`, made by `prepare.py`.
public struct Footage: Decodable, Equatable, Sendable {
    public let title: String
    public let recordings: [Recording]

    public init(title: String, recordings: [Recording]) throws {
        guard !recordings.isEmpty else { throw FootageError.empty }
        self.title = title
        self.recordings = recordings
    }

    public init(folder: URL) throws {
        self = try JSONDecoder().decode(
            Footage.self, from: Data(contentsOf: folder.appending(path: "footage.json"))
        )
        guard !recordings.isEmpty else { throw FootageError.empty }
    }
}
