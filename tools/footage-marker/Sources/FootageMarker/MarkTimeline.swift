import MarkerCore
import SwiftUI

/// The whole recording from left to right, with its marks. Drag to move, and drag the ends of the selected mark.
struct MarkTimeline: View {
    private struct Drag {
        let edge: Boundary
        let range: Range<Int>
    }

    let player: FootagePlayer
    @State private var drag: Drag?

    private static let space = "timeline"
    private static let height = 92.0

    var body: some View {
        let model = player.model
        GeometryReader { geometry in
            let scale = geometry.size.width / Double(model.recording.frames)
            ZStack(alignment: .topLeading) {
                RoundedRectangle(cornerRadius: 6)
                    .fill(.gray.opacity(0.22))
                    .contentShape(.rect)
                    .gesture(scrub(scale))
                if let pending = model.pending {
                    Rectangle()
                        .fill(.white.opacity(0.25))
                        .frame(width: Double(pending.count) * scale, height: Self.height)
                        .offset(x: Double(pending.lowerBound) * scale)
                        .allowsHitTesting(false)
                }
                ForEach(model.currentMarks) { bar($0, scale) }
                Rectangle()
                    .fill(.white)
                    .frame(width: 2, height: Self.height)
                    .shadow(color: .black, radius: 1)
                    .offset(x: (Double(model.frame) + 0.5) * scale - 1)
                    .allowsHitTesting(false)
                if let selected = model.selected { handles(for: selected, scale) }
            }
        }
        .coordinateSpace(.named(Self.space))
        .frame(height: Self.height)
    }

    // MARK: - Marks

    private func bar(_ mark: Mark, _ scale: Double) -> some View {
        let isSelected = mark.id == player.model.selection
        let range = isSelected ? drag?.range ?? mark.range : mark.range
        let isSpot = mark.rating.lane == .spot
        let width = isSpot ? 14 : max(Double(range.count) * scale, 3)
        return RoundedRectangle(cornerRadius: isSpot ? 7 : 4)
            .fill(mark.rating.color.opacity(isSelected ? 1 : 0.7))
            .strokeBorder(isSelected ? .white : .clear, lineWidth: 2)
            .frame(width: width, height: mark.rating.lane.height)
            .contentShape(.rect)
            .onTapGesture { player.change { player.model.select(mark.id) } }
            .help(mark.note.isEmpty ? mark.rating.title : "\(mark.rating.title): \(mark.note)")
            .accessibilityLabel(mark.rating.title)
            .accessibilityAddTraits(.isButton)
            .offset(
                x: isSpot ? (Double(range.lowerBound) + 0.5) * scale - 7 : Double(range.lowerBound) * scale,
                y: mark.rating.lane.top
            )
    }

    @ViewBuilder
    private func handles(for mark: Mark, _ scale: Double) -> some View {
        if mark.rating.lane != .spot {
            let range = drag?.range ?? mark.range
            handle(.start, of: mark, at: Double(range.lowerBound) * scale - 10, scale)
            handle(.end, of: mark, at: Double(range.upperBound) * scale, scale)
        }
    }

    private func handle(_ edge: Boundary, of mark: Mark, at left: Double, _ scale: Double) -> some View {
        RoundedRectangle(cornerRadius: 3)
            .fill(.white)
            .frame(width: 10, height: mark.rating.lane.height + 6)
            .contentShape(.rect.inset(by: -4))
            .pointerStyle(.frameResize(position: edge == .start ? .leading : .trailing))
            .gesture(resize(edge, of: mark, scale))
            .offset(x: left, y: mark.rating.lane.top - 3)
    }

    // MARK: - Dragging

    private func scrub(_ scale: Double) -> some Gesture {
        DragGesture(minimumDistance: 0, coordinateSpace: .named(Self.space))
            .onChanged { player.show(Int(($0.location.x / scale).rounded(.down))) }
    }

    /// The mark changes once, when the drag ends, so that it is one step to undo.
    private func resize(_ edge: Boundary, of mark: Mark, _ scale: Double) -> some Gesture {
        DragGesture(minimumDistance: 1, coordinateSpace: .named(Self.space))
            .onChanged { value in
                let model = player.model
                let original = edge == .start ? mark.range.lowerBound : mark.range.upperBound
                let frame = original + Int((value.translation.width / scale).rounded())
                guard let range = model.marks.range(moving: edge, of: mark.id, to: frame, in: model.recording)
                else { return }
                drag = Drag(edge: edge, range: range)
                player.peek(at: edge == .start ? range.lowerBound : range.upperBound - 1)
            }
            .onEnded { _ in
                if let drag {
                    player.change {
                        player.model.move(edge, to: edge == .start ? drag.range.lowerBound : drag.range.upperBound)
                    }
                }
                drag = nil
            }
    }
}

private extension Rating.Lane {
    var top: Double {
        switch self {
        case .spot: 4
        case .highlight: 26
        case .quality: 58
        }
    }

    var height: Double {
        switch self {
        case .spot: 14
        case .highlight: 26
        case .quality: 28
        }
    }
}
