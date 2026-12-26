import AVFoundation
import Observation
import StoryboardCore
import StoryboardPlayback
import StoryboardPresentation

/// Keeps the video and the model in step: playback moves the current shot, and choices change the video.
@Observable
final class StoryboardPlayer {
    let model: StoryboardModel
    let avPlayer = AVPlayer()
    private(set) var error: String?

    private let folder: URL
    @ObservationIgnored private var timeObserver: Any?
    @ObservationIgnored private var isSeeking = false
    @ObservationIgnored private var loadedClips: [Clip] = []
    @ObservationIgnored private var video: ComposedStoryboard?

    init(model: StoryboardModel, folder: URL) {
        self.model = model
        self.folder = folder
        avPlayer.actionAtItemEnd = .pause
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
        setPlaying(!model.isPlaying)
        if model.isPlaying {
            seek(toFrame: model.timeline.leadInFrame(forShot: model.currentIndex))
        }
    }

    func show(_ index: Int) {
        model.go(to: index)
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
    private func matchPlaying() {
        avPlayer.isMuted = !model.isPlaying
        avPlayer.currentItem?.videoComposition = model.isPlaying ? video?.dissolves : video?.cuts
    }

    // MARK: - Following the video

    private func reached(_ time: CMTime) {
        guard !isSeeking, avPlayer.currentItem != nil else { return }
        let step = model.timeline.step(
            atFrame: StoryboardComposer.frame(at: time),
            currentShot: model.currentIndex,
            isPlaying: model.isPlaying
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
        seek(toFrame: model.timeline.startFrame(ofShot: model.currentIndex))
    }

    private func seek(toFrame frame: Int) {
        isSeeking = true
        let time = StoryboardComposer.time(frame: frame)
        avPlayer.seek(to: time, toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] finished in
            // An unfinished seek was replaced by a newer one, which will finish instead.
            guard finished else { return }
            Task { @MainActor in
                self?.isSeeking = false
                self?.avPlayer.play()
            }
        }
    }
}
