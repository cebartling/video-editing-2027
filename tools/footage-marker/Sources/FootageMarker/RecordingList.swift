import MarkerCore
import SwiftUI

/// Every recording, with a check beside the ones that have marks.
struct RecordingList: View {
    let player: FootagePlayer

    var body: some View {
        let model = player.model
        VStack(alignment: .leading, spacing: 8) {
            Text(model.footage.title).font(.headline)
            Text(model.left == 0 ? "All have marks" : "\(model.left) of \(model.footage.recordings.count) left")
                .foregroundStyle(.secondary)
            ScrollViewReader { scroll in
                ScrollView {
                    VStack(spacing: 2) {
                        ForEach(Array(model.footage.recordings.enumerated()), id: \.element.id) { index, recording in
                            row(index, recording).id(index)
                        }
                    }
                }
                .onChange(of: model.index) { _, index in scroll.scrollTo(index) }
            }
        }
        .frame(width: 190, alignment: .leading)
    }

    private func row(_ index: Int, _ recording: Recording) -> some View {
        let isCurrent = index == player.model.index
        let isMarked = !player.model.marks[recording].isEmpty
        return Button { player.go(to: index) } label: {
            HStack {
                Image(systemName: isMarked ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(isMarked ? .green : .secondary)
                    .accessibilityLabel(isMarked ? "Has marks" : "No marks")
                Text(recording.id)
                Spacer()
                Text(recording.clock(atFrame: recording.frames).dropLast(3))
                    .foregroundStyle(.secondary)
            }
            .monospacedDigit()
            .padding(.horizontal, 8)
            .padding(.vertical, 6)
            .background(isCurrent ? Color.accentColor.opacity(0.35) : .clear, in: .rect(cornerRadius: 6))
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
    }
}
