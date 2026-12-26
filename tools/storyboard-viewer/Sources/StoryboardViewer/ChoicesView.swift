import AVFoundation
import StoryboardCore
import StoryboardPlayback
import SwiftUI

/// The planned clip and the others that could replace it, numbered to match the keys.
struct ChoicesView: View {
    let player: StoryboardPlayer

    var body: some View {
        let model = player.model
        HStack(alignment: .top, spacing: 12) {
            ForEach(Array(model.currentShot.choices.enumerated()), id: \.element.media) { index, clip in
                Button { player.choose(number: index + 1) } label: {
                    VStack(alignment: .leading, spacing: 4) {
                        Thumbnail(url: player.mediaURL(for: clip))
                            .frame(width: 176, height: 99)
                            .clipShape(.rect(cornerRadius: 6))
                            .overlay {
                                RoundedRectangle(cornerRadius: 6)
                                    .strokeBorder(clip == model.currentClip ? .orange : .clear, lineWidth: 4)
                            }
                        Text("\(index + 1). \(clip.title)").font(.callout).lineLimit(1)
                        Text(clip.kind.label).font(.caption).foregroundStyle(.secondary)
                    }
                    .frame(width: 176, alignment: .leading)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Use \(clip.title)")
            }
            Spacer(minLength: 0)
        }
    }
}

private struct Thumbnail: View {
    let url: URL
    @State private var image: CGImage?

    var body: some View {
        ZStack {
            Color.black
            if let image { Image(decorative: image, scale: 1).resizable().scaledToFit() }
        }
        .task(id: url) {
            let generator = AVAssetImageGenerator(asset: AVURLAsset(url: url))
            generator.maximumSize = CGSize(width: 352, height: 198)
            // A missing file leaves the picture black; choosing it shows the error.
            image = try? await generator.image(at: StoryboardComposer.time(frame: 24)).image
        }
    }
}

private extension ClipKind {
    var label: String {
        switch self {
        case .gopro: "GoPro clip"
        case .drone: "Drone clip"
        case .phone: "Phone clip"
        case .photo: "Photo"
        case .card: "Framed photo"
        case .map: "Map"
        }
    }
}
