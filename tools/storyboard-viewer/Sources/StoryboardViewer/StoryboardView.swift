import AVKit
import StoryboardCore
import StoryboardPresentation
import SwiftUI

struct StoryboardView: View {
    let player: StoryboardPlayer
    @FocusState private var focus: Field?

    enum Field { case keys, note }

    private var model: StoryboardModel { player.model }

    var body: some View {
        VStack(spacing: 14) {
            if let error = model.saveError { ErrorBanner(text: "Your answer was not saved. \(error)") }
            if let error = player.error { ErrorBanner(text: error) }
            header
            picture
            details
            if !model.isPlaying, model.currentShot.choices.count > 1 { ChoicesView(player: player) }
            // Nothing that comes and goes may be below here, so the buttons stay under the pointer.
            ReviewControls(player: player, focus: $focus)
            ShotStrip(player: player)
            Text(Self.help).font(.callout).foregroundStyle(.secondary)
        }
        .padding(18)
        .focusable()
        .focusEffectDisabled()
        .focused($focus, equals: .keys)
        .onAppear { focus = .keys }
        .onChange(of: model.currentIndex) { focus = .keys }
        .onKeyPress(phases: [.down, .repeat], action: handle)
    }

    private static let help = """
    ← → shot   G like   B don't like   J K L backward, pause, forward   Shift+J/L half speed   \
    , . one frame   Shift+← → one second   Space play all
    """

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(model.currentShot.part).font(.title2.bold())
            Spacer()
            if model.hasDisliked {
                Button("Next disliked") { player.nextDisliked() }
            }
            Text(model.unanswered == 0 ? "All answered" : "\(model.unanswered) to answer")
                .foregroundStyle(.secondary)
            Text("Shot \(model.currentIndex + 1) of \(model.storyboard.shots.count)")
                .font(.title2.bold().monospacedDigit())
        }
    }

    private var picture: some View {
        PlayerSurface(player: player.avPlayer)
            // A click would give the video the keyboard.
            .allowsHitTesting(false)
            .aspectRatio(16 / 9, contentMode: .fit)
            .overlay(alignment: .topLeading) {
                Text(model.currentShot.caption)
                    .font(.title.bold())
                    .shadow(color: .black, radius: 4)
                    .padding(20)
            }
            .clipShape(.rect(cornerRadius: 8))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var details: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(model.currentClip.title).font(.title3.bold())
            Text(model.currentShot.why).foregroundStyle(.secondary)
            Text("\(Timeline.seconds(frames: model.currentShot.frames), specifier: "%.1f") seconds")
                .foregroundStyle(.secondary)
        }
    }

    // MARK: - Keys

    private func handle(_ press: KeyPress) -> KeyPress.Result {
        // While typing a note, every key belongs to the text field.
        guard focus != .note, press.modifiers.isDisjoint(with: [.command, .control, .option]) else { return .ignored }
        let shift = press.modifiers.contains(.shift)
        switch press.key {
        case .leftArrow where shift: player.step(by: -StoryboardPlayer.oneSecond)
        case .rightArrow where shift: player.step(by: StoryboardPlayer.oneSecond)
        case .leftArrow, .upArrow: player.previous()
        case .rightArrow, .downArrow: player.next()
        case ",": player.step(by: -1)
        case ".": player.step(by: 1)
        // Holding any other key does nothing more.
        case _ where press.phase == .repeat: break
        case .space: player.togglePlaying()
        default: return character(press.characters.lowercased(), shift: shift)
        }
        return .handled
    }

    /// The letters mean the same as in the footage marker.
    private func character(_ character: String, shift: Bool) -> KeyPress.Result {
        switch character {
        case "g": model.toggle(.like)
        case "b", "d": model.toggle(.dislike)
        case "j": player.changeSpeed { shift ? model.play(at: -0.5) : model.backward() }
        case "k": player.changeSpeed(model.togglePaused)
        case "l": player.changeSpeed { shift ? model.play(at: 0.5) : model.forward() }
        default:
            guard let number = Int(character), number > 0 else { return .ignored }
            player.choose(number: number)
        }
        return .handled
    }
}

private struct PlayerSurface: NSViewRepresentable {
    let player: AVPlayer

    func makeNSView(context _: Context) -> AVPlayerView {
        let view = AVPlayerView()
        view.controlsStyle = .none
        view.player = player
        return view
    }

    func updateNSView(_ view: AVPlayerView, context _: Context) {
        view.player = player
    }
}
