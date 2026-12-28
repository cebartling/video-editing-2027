import StoryboardCore
import StoryboardPresentation
import SwiftUI

/// Everything used while reviewing, centered just above the strip of shots to keep the pointer in one place.
struct ReviewControls: View {
    private static let sideWidth = 130.0

    let player: StoryboardPlayer
    @FocusState.Binding var focus: StoryboardView.Field?

    private var model: StoryboardModel { player.model }

    var body: some View {
        VStack(spacing: 10) {
            if !model.isPlaying { reasons }
            playback
            if !model.isPlaying { note }
            rating
        }
        .controlSize(.large)
        .frame(maxWidth: .infinity)
    }

    // MARK: - Playing

    private var playback: some View {
        HStack(spacing: 14) {
            Button { act(player.togglePlaying) } label: {
                Label(model.isPlaying ? "Repeat shot" : "Play all", systemImage: model.isPlaying ? "repeat" : "film")
            }
            .frame(width: Self.sideWidth, alignment: .trailing)
            HStack(spacing: 6) {
                Button("−1 s") { act { player.step(by: -StoryboardPlayer.oneSecond) } }
                icon("Back one frame (,)", "backward.frame.fill") { player.step(by: -1) }
                icon("Play backward (J)", "arrowtriangle.backward.fill") { player.changeSpeed(model.backward) }
                icon(model.isPaused ? "Play (K)" : "Pause (K)", model.isPaused ? "play.fill" : "pause.fill") {
                    player.changeSpeed(model.togglePaused)
                }
                icon("Play faster (L)", "forward.fill") { player.changeSpeed(model.forward) }
                icon("Forward one frame (.)", "forward.frame.fill") { player.step(by: 1) }
                Button("+1 s") { act { player.step(by: StoryboardPlayer.oneSecond) } }
            }
            // The same width on both sides keeps the buttons in the middle.
            Text(speed).foregroundStyle(.secondary).frame(width: Self.sideWidth, alignment: .leading)
        }
    }

    private var speed: String {
        switch abs(model.rate) {
        case 0: "Paused"
        case 0.5: model.rate > 0 ? "Half speed" : "½× backward"
        case let speed: "\(Int(speed))×" + (model.rate > 0 ? "" : " backward")
        }
    }

    // MARK: - Rating

    private var rating: some View {
        HStack(spacing: 8) {
            Button("Previous", systemImage: "chevron.left") { act(player.previous) }
                .disabled(model.currentIndex == 0)
            verdict("Like  G", "hand.thumbsup.fill", .like, .green)
            verdict("Don't like  B", "hand.thumbsdown.fill", .dislike, .red)
            Button { act(player.next) } label: {
                HStack { Text("Next"); Image(systemName: "chevron.right") }
            }
            .disabled(model.currentIndex == model.storyboard.shots.count - 1)
        }
    }

    private func verdict(_ title: String, _ image: String, _ verdict: Verdict, _ color: Color) -> some View {
        Toggle(title, systemImage: image, isOn: Binding(
            get: { model.currentOpinion?.verdict == verdict },
            set: { _ in act { model.toggle(verdict) } }
        ))
        .toggleStyle(.button)
        .tint(color)
    }

    private var note: some View {
        TextField("Note (Return when done)", text: Bindable(model).note)
            .textFieldStyle(.roundedBorder)
            .frame(width: 440)
            .focused($focus, equals: .note)
            .onSubmit { focus = .keys }
            .onExitCommand { focus = .keys }
    }

    /// Always takes up its space, so the picture does not change size with every answer.
    private var reasons: some View {
        let isDisliked = model.currentOpinion?.verdict == .dislike
        return HStack {
            ForEach(DislikeReason.allCases, id: \.self) { reason in
                Toggle(reason.rawValue.capitalized, isOn: Binding(
                    get: { model.currentOpinion?.reason == reason },
                    set: { _ in act { model.toggle(reason) } }
                ))
                .toggleStyle(.button)
            }
        }
        .controlSize(.regular)
        .opacity(isDisliked ? 1 : 0)
        .disabled(!isDisliked)
        .accessibilityHidden(!isDisliked)
    }

    // MARK: - Buttons

    private func icon(_ title: String, _ image: String, action: @escaping () -> Void) -> some View {
        Button(title, systemImage: image) { act(action) }
            .labelStyle(.iconOnly)
            .help(title)
    }

    /// Gives the keyboard back to the keys, in case a note had it.
    private func act(_ action: () -> Void) {
        action()
        focus = .keys
    }
}
