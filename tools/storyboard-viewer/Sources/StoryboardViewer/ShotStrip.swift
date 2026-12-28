import StoryboardCore
import SwiftUI

/// Every shot from left to right, drawn to scale and grouped by part of the story.
struct ShotStrip: View {
    let player: StoryboardPlayer

    private static let partGap = 8.0
    private static let shotGap = 2.0
    private static let shotHeight = 26.0
    /// How much the current shot sticks out on every side.
    private static let growth = 6.0

    var body: some View {
        let parts = player.model.storyboard.parts
        GeometryReader { geometry in
            let gaps = Double(parts.count - 1) * Self.partGap
            let scale = (geometry.size.width - gaps) / Double(player.model.timeline.totalFrames)
            HStack(alignment: .top, spacing: Self.partGap) {
                ForEach(parts, id: \.shots) { part in
                    let isCurrent = part.shots.contains(player.model.currentIndex)
                    VStack(alignment: .leading, spacing: 4) {
                        HStack(spacing: 0) {
                            ForEach(part.shots, id: \.self) { block($0, scale: scale) }
                        }
                        Text(part.name)
                            .font(.caption.weight(isCurrent ? .bold : .regular))
                            .foregroundStyle(isCurrent ? .primary : .secondary)
                            .lineLimit(1)
                    }
                    .frame(width: width(of: part.shots, scale: scale), alignment: .leading)
                }
            }
        }
        .frame(height: 48 + 2 * Self.growth)
    }

    private func width(of shots: Range<Int>, scale: Double) -> Double {
        shots.reduce(0) { $0 + Double(player.model.storyboard.shots[$1].frames) * scale }
    }

    private func block(_ index: Int, scale: Double) -> some View {
        let isCurrent = index == player.model.currentIndex
        return Button { player.show(index) } label: {
            RoundedRectangle(cornerRadius: 3)
                .fill(color(of: index))
                .strokeBorder(isCurrent ? Color.primary : .clear, lineWidth: 3)
                // It grows over its neighbors instead of moving them.
                .padding(isCurrent ? -Self.growth : 0)
                .padding(.trailing, Self.shotGap)
                .frame(width: width(of: index ..< index + 1, scale: scale), height: Self.shotHeight)
                .padding(.vertical, Self.growth)
                .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .zIndex(isCurrent ? 1 : 0)
        .help("\(index + 1). \(player.model.clips[index].title)")
        .accessibilityLabel("Shot \(index + 1)")
    }

    private func color(of index: Int) -> Color {
        switch player.model.opinion(ofShot: index)?.verdict {
        case .like: .green
        case .dislike: .red
        case nil: .gray
        }
    }
}
