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

    public func frames(ofShot index: Int) -> Range<Int> {
        starts[index] ..< (index + 1 < starts.count ? starts[index + 1] : totalFrames)
    }

    /// What the player should do on reaching a frame. The speed is negative when playing backward.
    public func step(atFrame frame: Int, currentShot: Int, isPlaying: Bool, speed: Double) -> PlaybackStep {
        let range = isPlaying ? 0 ..< totalFrames : frames(ofShot: currentShot)
        // Turning back at the last frame means the next shot never flashes up. Fast playback skips frames,
        // so it turns back that much sooner.
        let margin = max(1, Int(abs(speed).rounded(.up)))
        let isInside = speed < 0
            ? frame >= range.lowerBound + margin && frame < range.upperBound
            : frame >= range.lowerBound && frame < range.upperBound - margin
        if isPlaying { return isInside ? .show(shot(atFrame: frame)) : .finish }
        return isInside ? .show(currentShot) : .restart
    }

    /// Where a repeating shot begins: at its end when playing backward.
    public func repeatFrame(ofShot index: Int, speed: Double) -> Int {
        let range = frames(ofShot: index)
        return speed < 0 ? range.upperBound - 1 : range.lowerBound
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
