import AppKit
import Observation
import StoryboardCore
import StoryboardPresentation

/// The open storyboard folder, if there is one.
@Observable
final class Session {
    private(set) var player: StoryboardPlayer?
    private(set) var error: String?

    func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.message = "Choose a folder made by storyboard-prep."
        guard panel.runModal() == .OK, let folder = panel.url else { return }
        Task { await open(folder) }
    }

    func open(_ folder: URL) async {
        do {
            let file = ReviewFile(folder: folder)
            let model = try StoryboardModel(
                storyboard: Storyboard(folder: folder), review: file.load(), save: file.save
            )
            let player = StoryboardPlayer(model: model, folder: folder)
            self.player?.close()
            self.player = player
            error = nil
            await player.reload()
        } catch {
            self.error = "Could not open “\(folder.lastPathComponent)”. \(error.localizedDescription)"
        }
    }
}
