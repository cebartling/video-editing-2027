import AVFoundation
import MarkerCore
import MarkerPresentation
import Observation

/// Keeps the video and the model in step: playback moves the current frame, and commands move the video.
@Observable
final class FootagePlayer {
    private static let fastest: Float = 4

    let model: MarkerModel
    let avPlayer = AVPlayer()
    /// 0 when stopped, and negative when playing backward.
    private(set) var speed: Float = 0
    private(set) var error: String?

    private let folder: URL
    @ObservationIgnored private var timeObserver: Any?
    @ObservationIgnored private var isSeeking = false
    @ObservationIgnored private var wanted: Int?
    /// Where to stop when playing one part.
    @ObservationIgnored private var stopFrame: Int?
    @ObservationIgnored private var loaded: Recording.ID?

    init(model: MarkerModel, folder: URL) {
        self.model = model
        self.folder = folder
        avPlayer.actionAtItemEnd = .pause
        avPlayer.automaticallyWaitsToMinimizeStalling = false
        timeObserver = avPlayer.addPeriodicTimeObserver(
            forInterval: CMTime(value: 1, timescale: 60), queue: .main
        ) { [weak self] time in
            MainActor.assumeIsolated { self?.reached(time) }
        }
    }

    func close() {
        if let timeObserver { avPlayer.removeTimeObserver(timeObserver) }
        timeObserver = nil
        avPlayer.replaceCurrentItem(with: nil)
    }

    // MARK: - Recordings

    /// Loads the current recording, unless it is already loaded.
    func load() async {
        let recording = model.recording
        guard loaded != recording.id else { return }
        loaded = recording.id
        stop()
        error = nil
        let asset = AVURLAsset(url: folder.appending(path: recording.media))
        let isPlayable = await (try? asset.load(.isPlayable)) ?? false
        // Another recording may have been chosen while this one was loading.
        guard loaded == recording.id else { return }
        isSeeking = false
        wanted = nil
        guard isPlayable else {
            avPlayer.replaceCurrentItem(with: nil)
            error = "“\(recording.media)” is missing or is not a video."
            return
        }
        avPlayer.replaceCurrentItem(with: AVPlayerItem(asset: asset))
        showFrame()
    }

    func go(to index: Int) {
        model.go(to: index)
        Task { await load() }
    }

    // MARK: - Playing

    func togglePlaying() {
        if speed == 0 { play(at: 1) } else { stop() }
    }

    func play(at speed: Float) {
        guard avPlayer.currentItem != nil else { return }
        stopFrame = nil
        if speed > 0, model.frame >= model.recording.frames - 1 {
            model.frame = 0
            showFrame()
        }
        self.speed = speed
        // While a seek is running, playing starts when it finishes.
        if !isSeeking { avPlayer.rate = speed }
    }

    /// Plays forward, and faster each time.
    func forward() {
        play(at: speed > 0 ? min(speed * 2, Self.fastest) : 1)
    }

    /// Plays backward, and faster each time.
    func backward() {
        play(at: speed < 0 ? max(speed * 2, -Self.fastest) : -1)
    }

    func stop() {
        stopFrame = nil
        guard speed != 0 else { return }
        speed = 0
        avPlayer.pause()
        showFrame()
    }

    /// Plays the selected part, or the unfinished one, and stops at its end.
    func playPart() {
        guard let range = model.selected?.range ?? model.pending else { return }
        stop()
        // A crash is one frame, so show what led to it and what came next.
        let around = range.count == 1 ? 3 * model.recording.framesPerSecond : 0
        model.frame = max(0, range.lowerBound - around)
        showFrame()
        play(at: 1)
        stopFrame = min(range.upperBound - 1 + around, model.recording.frames - 1)
    }

    // MARK: - Moving

    func show(_ frame: Int) {
        stop()
        model.frame = min(max(frame, 0), model.recording.frames - 1)
        showFrame()
    }

    func step(by frames: Int) {
        show(model.frame + frames)
    }

    /// Shows a frame without moving the current one, for dragging an end of a part.
    func peek(at frame: Int) {
        stop()
        seek(to: frame)
    }

    /// Makes a change that may move to another frame or recording, then shows where it ended up.
    func change(_ change: () -> Void) {
        let frame = model.frame
        change()
        if model.recording.id != loaded {
            Task { await load() }
        } else if model.frame != frame {
            stop()
            showFrame()
        }
    }

    func undo() {
        change(model.undo)
    }

    func redo() {
        change(model.redo)
    }

    func showFrame() {
        seek(to: model.frame)
    }

    // MARK: - Following the video

    private func reached(_ time: CMTime) {
        guard speed != 0, !isSeeking, avPlayer.currentItem != nil else { return }
        let recording = model.recording
        let last = recording.frames - 1
        // A little slack, so a time just short of a frame counts as that frame.
        let frame = Int((time.seconds * Double(recording.timescale) / Double(recording.frameDuration) + 0.1)
            .rounded(.down))
        model.frame = min(max(frame, 0), last)
        if let stopFrame, model.frame >= stopFrame {
            model.frame = stopFrame
            stop()
        } else if speed > 0 ? model.frame >= last : model.frame <= 0 {
            stop()
        }
    }

    /// Shows an exact frame. While one seek runs, only the newest request waits, so dragging keeps up.
    private func seek(to frame: Int) {
        guard avPlayer.currentItem != nil else { return }
        wanted = frame
        guard !isSeeking else { return }
        isSeeking = true
        seekToWanted()
    }

    private func seekToWanted() {
        guard let frame = wanted, let item = avPlayer.currentItem else {
            isSeeking = false
            if speed != 0 { avPlayer.rate = speed }
            return
        }
        wanted = nil
        avPlayer.pause()
        let recording = model.recording
        let time = CMTime(
            value: CMTimeValue(frame * recording.frameDuration), timescale: CMTimeScale(recording.timescale)
        )
        avPlayer.seek(to: time, toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] _ in
            Task { @MainActor in
                // Loading another recording starts over.
                guard let self, self.avPlayer.currentItem === item else { return }
                self.seekToWanted()
            }
        }
    }
}
