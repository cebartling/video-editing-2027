import Foundation
@testable import StoryboardCore

func clip(_ id: String) -> Clip {
    Clip(id: id, title: "Clip \(id)", kind: .gopro, media: "media/\(id).mp4")
}

func shot(_ id: String, part: String = "Start", frames: Int = 24, alternatives: [String] = []) -> Shot {
    Shot(
        id: id, part: part, why: "Because", caption: "", frames: frames,
        clip: clip("\(id)-a"), alternatives: alternatives.map(clip)
    )
}

func temporaryFolder() throws -> URL {
    let folder = FileManager.default.temporaryDirectory.appending(path: "storyboard-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    return folder
}
