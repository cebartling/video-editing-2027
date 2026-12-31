import AVKit
import MarkerCore
import MarkerPresentation
import SwiftUI

struct MarkerView: View {
    let player: FootagePlayer
    @FocusState private var focus: Field?

    private enum Field { case keys, note }

    private var model: MarkerModel { player.model }

    var body: some View {
        VStack(spacing: 12) {
            if let error = model.saveError { ErrorBanner(text: "Your last change was not saved. \(error)") }
            if let error = player.error { ErrorBanner(text: error) }
            HStack(alignment: .top, spacing: 16) {
                RecordingList(player: player)
                PlayerSurface(player: player.avPlayer)
                    // A click would give the video the keyboard.
                    .allowsHitTesting(false)
                    .aspectRatio(16 / 9, contentMode: .fit)
                    .clipShape(.rect(cornerRadius: 8))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            transport
            MarkTimeline(player: player)
            ratings
            details.frame(height: 32)
            Text(Self.help).font(.callout).foregroundStyle(.secondary)
        }
        .padding(16)
        .focusable()
        .focusEffectDisabled()
        .focused($focus, equals: .keys)
        .onAppear { focus = .keys }
        .onKeyPress(phases: [.down, .repeat], action: handle)
    }

    /// What the Delete key sends, which is not the same as `KeyEquivalent.delete`.
    private static let backspace = KeyEquivalent("\u{7F}")

    private static let help = """
    Space play or stop   J K L backward, stop, forward   Shift+J/L half speed   ← → one frame   \
    Shift+← → one second   ↑ ↓ recording   [ ] previous or next mark
    """

    // MARK: - Moving

    private var transport: some View {
        HStack(spacing: 14) {
            Text(model.recording.clock(atFrame: model.frame)).font(.title.bold().monospacedDigit())
            Text("frame \(model.frame)").foregroundStyle(.secondary).monospacedDigit()
            Spacer()
            HStack(spacing: 6) {
                Button("−1 s") { player.step(by: -model.recording.framesPerSecond) }
                button("Back one frame", "backward.frame.fill") { player.step(by: -1) }
                button("Play backward", "arrowtriangle.backward.fill") { player.backward() }
                button(player.speed == 0 ? "Play" : "Stop", player.speed == 0 ? "play.fill" : "stop.fill") {
                    player.togglePlaying()
                }
                button("Play faster", "forward.fill") { player.forward() }
                button("Forward one frame", "forward.frame.fill") { player.step(by: 1) }
                Button("+1 s") { player.step(by: model.recording.framesPerSecond) }
            }
            .controlSize(.large)
            Spacer()
            Text(speed).foregroundStyle(.secondary).frame(width: 150, alignment: .trailing)
        }
    }

    private var speed: String {
        switch abs(player.speed) {
        case 0: "Stopped"
        case 0.5: player.speed > 0 ? "Half speed" : "Half speed, backward"
        case let speed: "\(Int(speed))×" + (player.speed > 0 ? "" : " backward")
        }
    }

    // MARK: - Marking

    private var ratings: some View {
        HStack(spacing: 8) {
            Button("Start  I") { mark(model.markStart) }.tint(model.start == nil ? nil : .blue)
            Button("End  O") { mark(model.markEnd) }.disabled(model.start == nil)
            Divider().frame(height: 22)
            ForEach([Rating.good, .highlight, .bad], id: \.self) { rating in
                ratingButton(rating) { model.rate(rating) }
                    .disabled(model.pending == nil && (model.selected?.rating.lane ?? .spot) == .spot)
            }
            Divider().frame(height: 22)
            ForEach([Rating.crash, .nearMiss], id: \.self) { rating in
                ratingButton(rating) { model.addSpot(rating) }
            }
            Spacer()
            Text("Whole recording:").foregroundStyle(.secondary)
            Button("Good  ⇧G") { mark { model.rateWhole(.good) } }
            Button("Bad  ⇧B") { mark { model.rateWhole(.bad) } }
        }
        .controlSize(.large)
        .buttonStyle(.bordered)
    }

    private func ratingButton(_ rating: Rating, action: @escaping () -> Void) -> some View {
        Button { mark(action) } label: {
            Label("\(rating.title)  \(rating.key)", systemImage: rating.symbol)
        }
        .tint(rating.color)
    }

    @ViewBuilder
    private var details: some View {
        if let selected = model.selected {
            HStack(spacing: 10) {
                Label(selected.rating.title, systemImage: selected.rating.symbol)
                    .foregroundStyle(selected.rating.color)
                    .bold()
                ends(of: selected)
                button("Play this part (P)", "play.rectangle.fill") { player.playPart() }
                TextField("Note (Return when done)", text: Bindable(model).note)
                    .textFieldStyle(.roundedBorder)
                    .focused($focus, equals: .note)
                    .onSubmit { focus = .keys }
                    .onExitCommand { focus = .keys }
                Button("Delete", systemImage: "trash") { mark(model.deleteSelected) }
                    .help("Delete this mark (Delete)")
            }
        } else {
            Text(hint).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    @ViewBuilder
    private func ends(of mark: Mark) -> some View {
        let recording = model.recording
        if mark.rating.lane == .spot {
            nudge(.start, recording.clock(atFrame: mark.range.lowerBound), "⌥← →")
        } else {
            nudge(.start, recording.clock(atFrame: mark.range.lowerBound), "⌥← →")
            Text("to")
            nudge(.end, recording.clock(atFrame: mark.range.upperBound), "⌥⇧← →")
            Text("\(recording.seconds(atFrame: mark.range.count), specifier: "%.1f") s").foregroundStyle(.secondary)
        }
    }

    private func nudge(_ edge: Boundary, _ time: String, _ keys: String) -> some View {
        HStack(spacing: 4) {
            button("One frame earlier (\(keys))", "minus") { player.change { model.nudge(edge, by: -1) } }
            Text(time).monospacedDigit()
            button("One frame later (\(keys))", "plus") { player.change { model.nudge(edge, by: 1) } }
        }
    }

    var hint: String {
        guard let start = model.start else {
            return "Press I where a part starts and O where it ends, then G, H or B. "
                + "Click a mark to change or delete it."
        }
        guard let pending = model.pending else {
            return "The end is before the start. Move past \(model.recording.clock(atFrame: start)), then press O."
        }
        return "From \(model.recording.clock(atFrame: pending.lowerBound)) to "
            + "\(model.recording.clock(atFrame: pending.upperBound)). Press G, H or B to rate it, or Esc to forget it."
    }

    // MARK: - Commands

    private func button(_ title: String, _ image: String, action: @escaping () -> Void) -> some View {
        Button(title, systemImage: image) {
            action()
            focus = .keys
        }
        .labelStyle(.iconOnly)
        .help(title)
    }

    private func mark(_ action: () -> Void) {
        player.change(action)
        focus = .keys
    }

    private func handle(_ press: KeyPress) -> KeyPress.Result {
        // While typing a note, every key belongs to the text field.
        guard focus != .note, press.modifiers.isDisjoint(with: [.command, .control]) else { return .ignored }
        let shift = press.modifiers.contains(.shift), option = press.modifiers.contains(.option)
        switch press.key {
        case .leftArrow: arrow(-1, shift: shift, option: option)
        case .rightArrow: arrow(1, shift: shift, option: option)
        case .upArrow where press.phase == .down: player.go(to: model.index - 1)
        case .downArrow where press.phase == .down: player.go(to: model.index + 1)
        // Holding any other key does nothing more.
        case _ where press.phase == .repeat: break
        case .space: player.togglePlaying()
        case .escape: model.clear()
        case .delete, .deleteForward, Self.backspace: mark(model.deleteSelected)
        default: return letter(press.characters.lowercased(), shift: shift)
        }
        return .handled
    }

    private func arrow(_ direction: Int, shift: Bool, option: Bool) {
        if option {
            player.change { model.nudge(shift ? .end : .start, by: direction) }
        } else {
            player.step(by: direction * (shift ? model.recording.framesPerSecond : 1))
        }
    }

    private func letter(_ letter: String, shift: Bool) -> KeyPress.Result {
        guard let command = commands(shift: shift)[letter] else { return .ignored }
        command()
        return .handled
    }

    private func commands(shift: Bool) -> [String: () -> Void] {
        func rate(_ rating: Rating) {
            mark { shift ? model.rateWhole(rating) : model.rate(rating) }
        }
        return [
            "j": { shift ? player.play(at: -0.5) : player.backward() },
            "k": player.stop,
            "l": { shift ? player.play(at: 0.5) : player.forward() },
            "i": { mark(model.markStart) },
            "o": { mark(model.markEnd) },
            "g": { rate(.good) },
            "h": { rate(.highlight) },
            "b": { rate(.bad) },
            "c": { mark { model.addSpot(.crash) } },
            "n": { mark { model.addSpot(.nearMiss) } },
            "p": player.playPart,
            "[": { player.change(model.selectPrevious) },
            "]": { player.change(model.selectNext) },
        ]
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
