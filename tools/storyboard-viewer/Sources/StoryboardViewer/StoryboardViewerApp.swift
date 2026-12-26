import SwiftUI

@main
struct StoryboardViewerApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @State private var session = Session()

    var body: some Scene {
        Window("Storyboard Viewer", id: "main") {
            ContentView(session: session)
                .frame(minWidth: 900, minHeight: 640)
                .task {
                    // `just open FOLDER` passes "-folder FOLDER". A bare path would count as a
                    // document to open, and then SwiftUI would not show the window.
                    if let path = UserDefaults.standard.string(forKey: "folder") {
                        await session.open(URL(filePath: path, directoryHint: .isDirectory))
                    }
                }
        }
        .defaultSize(width: 1280, height: 860)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Open Storyboard…") { session.chooseFolder() }
                    .keyboardShortcut("o")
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
