import AVFoundation
import Observation
import StoryboardCore
import StoryboardPlayback
import StoryboardPresentation

/// Keeps the video and the model in step: playback moves the current shot, and choices change the video.
@Observable
final class StoryboardPlayer {
    /// In frames, near enough for moving around.
    static let oneSecond = 24

    let model: StoryboardModel
    let avPlayer = AVPlayer()
    private(set) var error: String?

    private let folder: URL
    @ObservationIgnored private var timeObserver: Any?
    @ObservationIgnored private var isSeeking = false
    @ObservationIgnored private var frame = 0
    @ObservationIgnored private var wanted: Int?
    @ObservationIgnored private var loadedClips: [Clip] = []
    @ObservationIgnored private var video: ComposedStoryboard?

    init(model: StoryboardModel, folder: URL) {
        self.model = model
        self.folder = folder
        avPlayer.actionAtItemEnd = .pause
        avPlayer.automaticallyWaitsToMinimizeStalling = false
        timeObserver = avPlayer.addPeriodicTimeObserver(
            forInterval: StoryboardComposer.time(frame: 1), queue: .main
        ) { [weak self] time in
            MainActor.assumeIsolated { self?.reached(time) }
        }
    }

    func close() {
        if let timeObserver { avPlayer.removeTimeObserver(timeObserver) }
        timeObserver = nil
        avPlayer.replaceCurrentItem(with: nil)
    }

    func mediaURL(for clip: Clip) -> URL {
        folder.appending(path: clip.media)
    }

    // MARK: - Commands

    func togglePlaying() {
        model.togglePlaying()
        matchPlaying()
        if model.isPlaying {
            seek(toFrame: model.timeline.leadInFrame(forShot: model.currentIndex))
        }
    }

    /// Changes the speed, or pauses.
    func changeSpeed(_ change: () -> Void) {
        change()
        matchPlaying()
        guard !isSeeking, avPlayer.currentItem != nil else { return }
        avPlayer.rate = Float(model.rate)
        // Playback can stop between two frames, and the next step would then show the same picture again.
        if model.isPaused { seek(toFrame: StoryboardComposer.frame(at: avPlayer.currentTime())) }
    }

    /// Pauses, and moves within the shot, or within the whole video while playing all of it.
    func step(by frames: Int) {
        changeSpeed(model.pause)
        let timeline = model.timeline
        let range = model.isPlaying ? 0 ..< timeline.totalFrames : timeline.frames(ofShot: model.currentIndex)
        let target = min(max(frame + frames, range.lowerBound), range.upperBound - 1)
        model.go(to: timeline.shot(atFrame: target))
        seek(toFrame: target)
    }

    func show(_ index: Int) {
        model.show(index)
        matchPlaying()
        seekToCurrentShot()
    }

    func next() {
        show(model.currentIndex + 1)
    }

    func previous() {
        show(model.currentIndex - 1)
    }

    func nextDisliked() {
        setPlaying(false)
        model.nextDisliked()
        seekToCurrentShot()
    }

    func choose(number: Int) {
        setPlaying(false)
        model.choose(number: number)
        Task { await reload() }
    }

    /// Rebuilds the video from the clips in use and starts it at the current shot.
    func reload() async {
        let clips = model.clips
        guard clips != loadedClips else { return }
        loadedClips = clips
        let pieces = zip(clips, model.storyboard.shots).map {
            StoryboardComposer.Piece(url: mediaURL(for: $0), frames: $1.frames)
        }
        do {
            let video = try await StoryboardComposer.compose(
                pieces, handle: model.storyboard.handle,
                music: model.storyboard.music.map { folder.appending(path: $0) }
            )
            // A newer choice may have been made while this one was loading.
            guard clips == loadedClips else { return }
            self.video = video
            avPlayer.replaceCurrentItem(with: AVPlayerItem(asset: video.asset))
            isSeeking = false
            matchPlaying()
            error = nil
            seekToCurrentShot()
        } catch {
            self.error = error.localizedDescription
        }
    }

    // MARK: - Playing or repeating

    private func setPlaying(_ isPlaying: Bool) {
        model.isPlaying = isPlaying
        matchPlaying()
    }

    /// Dissolves and music belong to Play. A repeating shot is silent and shows nothing of its neighbors.
    /// Music is only worth hearing at normal speed.
    private func matchPlaying() {
        avPlayer.isMuted = !model.isPlaying || model.rate != 1
        let look = model.isPlaying ? video?.dissolves : video?.cuts
        if avPlayer.currentItem?.videoComposition !== look { avPlayer.currentItem?.videoComposition = look }
    }

    // MARK: - Following the video

    private func reached(_ time: CMTime) {
        guard !isSeeking, !model.isPaused, avPlayer.currentItem != nil else { return }
        frame = StoryboardComposer.frame(at: time)
        let step = model.timeline.step(
            atFrame: frame, currentShot: model.currentIndex, isPlaying: model.isPlaying, speed: model.rate
        )
        switch step {
        case let .show(index):
            if index != model.currentIndex { model.go(to: index) }
        case .restart:
            seekToCurrentShot()
        case .finish:
            setPlaying(false)
        }
    }

    private func seekToCurrentShot() {
        seek(toFrame: model.timeline.repeatFrame(ofShot: model.currentIndex, speed: model.rate))
    }

    /// Shows an exact frame. While one seek runs, only the newest request waits, so holding a key keeps up.
    private func seek(toFrame frame: Int) {
        self.frame = frame
        guard avPlayer.currentItem != nil else { return }
        wanted = frame
        guard !isSeeking else { return }
        isSeeking = true
        seekToWanted()
    }

    private func seekToWanted() {
        guard let frame = wanted, let item = avPlayer.currentItem else {
            isSeeking = false
            avPlayer.rate = Float(model.rate)
            return
        }
        wanted = nil
        avPlayer.pause()
        avPlayer.seek(
            to: StoryboardComposer.time(frame: frame), toleranceBefore: .zero, toleranceAfter: .zero
        ) { [weak self] _ in
            Task { @MainActor in
                // A reloaded video starts over.
                guard let self, self.avPlayer.currentItem === item else { return }
                self.seekToWanted()
            }
        }
    }
}
