import AVKit
import StoryboardCore
import StoryboardPresentation
import SwiftUI

struct StoryboardView: View {
    let player: StoryboardPlayer
    @FocusState private var focus: Field?

    private enum Field { case keys, note }

    private var model: StoryboardModel { player.model }

    var body: some View {
        VStack(spacing: 14) {
            if let error = model.saveError { ErrorBanner(text: "Your answer was not saved. \(error)") }
            if let error = player.error { ErrorBanner(text: error) }
            header
            picture
            details
            if !model.isPlaying { ChoicesView(player: player) }
            ShotStrip(player: player)
        }
        .padding(18)
        .focusable()
        .focusEffectDisabled()
        .focused($focus, equals: .keys)
        .onAppear { focus = .keys }
        .onKeyPress(action: handle)
    }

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
        HStack(alignment: .top, spacing: 16) {
            VStack(alignment: .leading, spacing: 4) {
                Text(model.currentClip.title).font(.title3.bold())
                Text(model.currentShot.why).foregroundStyle(.secondary)
                Text("\(Timeline.seconds(frames: model.currentShot.frames), specifier: "%.1f") seconds")
                    .foregroundStyle(.secondary)
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 8) {
                HStack {
                    Button(playTitle, systemImage: model.isPlaying ? "stop.fill" : "play.fill") {
                        player.togglePlaying()
                    }
                    verdictButton("Like", "hand.thumbsup.fill", .like, .green)
                    verdictButton("Don't like", "hand.thumbsdown.fill", .dislike, .red)
                }
                .controlSize(.large)
                if !model.isPlaying {
                    if model.currentOpinion?.verdict == .dislike { reasons }
                    TextField("Note", text: Bindable(model).note)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 340)
                        .focused($focus, equals: .note)
                        .onSubmit { focus = .keys }
                        .onExitCommand { focus = .keys }
                }
            }
        }
    }

    private var playTitle: String {
        model.isPlaying ? "Stop" : "Play all"
    }

    private func verdictButton(_ title: String, _ image: String, _ verdict: Verdict, _ color: Color) -> some View {
        Toggle(title, systemImage: image, isOn: Binding(
            get: { model.currentOpinion?.verdict == verdict },
            set: { _ in model.toggle(verdict) }
        ))
        .toggleStyle(.button)
        .tint(color)
    }

    private var reasons: some View {
        HStack {
            ForEach(DislikeReason.allCases, id: \.self) { reason in
                Toggle(reason.rawValue.capitalized, isOn: Binding(
                    get: { model.currentOpinion?.reason == reason },
                    set: { _ in model.toggle(reason) }
                ))
                .toggleStyle(.button)
            }
        }
    }

    private func handle(_ press: KeyPress) -> KeyPress.Result {
        // While typing a note, every key belongs to the text field.
        guard focus != .note, press.modifiers.isDisjoint(with: [.command, .control, .option]) else { return .ignored }
        switch press.key {
        case .space: player.togglePlaying()
        case .rightArrow: player.next()
        case .leftArrow: player.previous()
        case "l": model.toggle(.like)
        case "d": model.toggle(.dislike)
        default:
            guard let number = Int(press.characters), number > 0 else { return .ignored }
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
