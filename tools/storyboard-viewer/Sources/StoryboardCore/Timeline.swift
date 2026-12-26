/// Where each shot starts and ends, counted in video frames.
public struct Timeline: Equatable, Sendable {
    /// 24000/1001, the frame rate of every video in this project.
    public static let timescale = 24000
    public static let frameDuration = 1001

    public static func seconds(frames: Int) -> Double {
        Double(frames * frameDuration) / Double(timescale)
    }

    private let starts: [Int]
    public let totalFrames: Int

    public init(frames: [Int]) {
        var start = 0
        starts = frames.map { length in
            defer { start += length }
            return start
        }
        totalFrames = start
    }

    public func startFrame(ofShot index: Int) -> Int {
        starts[index]
    }

    public func shot(atFrame frame: Int) -> Int {
        starts.lastIndex { $0 <= frame } ?? 0
    }

    /// What the player should do on reaching a frame.
    public func step(atFrame frame: Int, currentShot: Int, isPlaying: Bool) -> PlaybackStep {
        if isPlaying {
            return frame >= totalFrames - 1 ? .finish : .show(shot(atFrame: frame))
        }
        let end = currentShot + 1 < starts.count ? starts[currentShot + 1] : totalFrames
        // The last frame restarts the shot, so the next one never flashes up.
        return (starts[currentShot] ..< end - 1).contains(frame) ? .show(currentShot) : .restart
    }

    /// About two seconds before a shot, to see how the video flows into it.
    public func leadInFrame(forShot index: Int) -> Int {
        max(startFrame(ofShot: index) - 48, 0)
    }
}

public enum PlaybackStep: Equatable, Sendable {
    case show(Int)
    case restart
    case finish
}
