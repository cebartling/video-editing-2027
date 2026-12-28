import SwiftUI

struct ContentView: View {
    let session: Session

    var body: some View {
        VStack(spacing: 0) {
            if let error = session.error { ErrorBanner(text: error) }
            if let player = session.player {
                MarkerView(player: player)
                    .id(ObjectIdentifier(player))
            } else {
                ContentUnavailableView {
                    Label("No footage open", systemImage: "film.stack")
                } description: {
                    Text("Open a folder made by prepare.py.")
                } actions: {
                    Button("Open Footage…") { session.chooseFolder() }
                }
            }
        }
    }
}

struct ErrorBanner: View {
    let text: String

    var body: some View {
        Label(text, systemImage: "exclamationmark.triangle.fill")
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(10)
            .background(.red.opacity(0.25))
    }
}
