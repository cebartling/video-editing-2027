import SwiftUI

@main
struct FootageMarkerApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @State private var session = Session()

    var body: some Scene {
        Window("Footage Marker", id: "main") {
            ContentView(session: session)
                .frame(minWidth: 1000, minHeight: 700)
                .preferredColorScheme(.dark)
                .task {
                    // `just open FOLDER` passes "-folder FOLDER". A bare path would count as a
                    // document to open, and then SwiftUI would not show the window.
                    if let path = UserDefaults.standard.string(forKey: "folder") {
                        await session.open(URL(filePath: path, directoryHint: .isDirectory))
                    }
                }
        }
        .defaultSize(width: 1360, height: 940)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Open Footage…") { session.chooseFolder() }
                    .keyboardShortcut("o")
            }
            CommandGroup(replacing: .undoRedo) {
                Button("Undo") { session.player?.undo() }
                    .keyboardShortcut("z")
                    .disabled(session.player?.model.canUndo != true)
                Button("Redo") { session.player?.redo() }
                    .keyboardShortcut("z", modifiers: [.command, .shift])
                    .disabled(session.player?.model.canRedo != true)
            }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_: Notification) {
        // Without an .app bundle, macOS would not show a window or menu bar.
        NSApplication.shared.setActivationPolicy(.regular)
        NSApplication.shared.activate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool {
        true
    }
}
