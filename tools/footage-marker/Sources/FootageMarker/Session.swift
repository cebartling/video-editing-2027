import AppKit
import MarkerCore
import MarkerPresentation
import Observation

/// The open footage folder, if there is one.
@Observable
final class Session {
    private(set) var player: FootagePlayer?
    private(set) var error: String?

    func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.message = "Choose a folder made by prepare.py."
        guard panel.runModal() == .OK, let folder = panel.url else { return }
        Task { await open(folder) }
    }

    func open(_ folder: URL) async {
        do {
            let footage = try Footage(folder: folder)
            let file = MarksFile(folder: folder)
            let model = try MarkerModel(footage: footage, marks: file.load(for: footage)) {
                try file.save($0, for: footage)
            }
            let player = FootagePlayer(model: model, folder: folder)
            self.player?.close()
            self.player = player
            error = nil
            await player.load()
        } catch {
            self.error = "Could not open “\(folder.lastPathComponent)”. \(error.localizedDescription)"
        }
    }
}
