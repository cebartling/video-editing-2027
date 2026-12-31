import AppKit
@testable import FootageMarker
import MarkerCore
import MarkerPresentation
import SwiftUI
import Testing

/// A test run is never the active app, and a view there normally ignores clicks.
private final class ClickableView<Content: View>: NSHostingView<Content> {
    override func acceptsFirstMouse(for _: NSEvent?) -> Bool { true }
}

/// Sends real mouse and key events to the window, because the timeline and the keys have no other way in.
@MainActor
struct WindowTests {
    private static let size = CGSize(width: 1032, height: 800)
    private let model: MarkerModel
    private let window: NSWindow

    /// The timeline is 1000 points wide and starts at 16, so 1000 frames make a frame a point.
    init() throws {
        let recording = Recording(id: "one", media: "missing.mp4", frames: 1000)
        model = try MarkerModel(footage: Footage(title: "Ride", recordings: [recording]), marks: Marks()) { _ in }
        let player = FootagePlayer(model: model, folder: FileManager.default.temporaryDirectory)
        window = NSWindow(
            contentRect: CGRect(origin: .zero, size: Self.size), styleMask: [.titled], backing: .buffered, defer: false
        )
        window.isReleasedWhenClosed = false
        window.contentView = ClickableView(rootView: MarkerView(player: player))
        window.orderFrontRegardless()
        settle()
    }

    private func settle() {
        RunLoop.main.run(until: .now + 0.15)
    }

    /// Distance from the bottom of the window to each lane of the timeline.
    private enum Height {
        static let empty = 205.0, spot = 206.0, highlight = 178.0, quality = 145.0
    }

    private func drag(from start: Double, to end: Double, at height: Double) {
        func send(_ type: NSEvent.EventType, _ frame: Double) {
            guard let event = NSEvent.mouseEvent(
                with: type, location: CGPoint(x: 16 + frame, y: height), modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil,
                eventNumber: 0, clickCount: 1, pressure: 1
            ) else { return }
            window.sendEvent(event)
            RunLoop.main.run(until: .now + 0.03)
        }
        send(.leftMouseDown, start)
        if start != end {
            for step in 1 ... 4 { send(.leftMouseDragged, start + (end - start) * Double(step) / 4) }
        }
        send(.leftMouseUp, end)
        settle()
    }

    private func press(_ characters: String, code: UInt16) {
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            guard let event = NSEvent.keyEvent(
                with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                windowNumber: window.windowNumber, context: nil, characters: characters,
                charactersIgnoringModifiers: characters, isARepeat: false, keyCode: code
            ) else { return }
            window.sendEvent(event)
        }
        settle()
    }

    private func addPart() {
        model.frame = 200
        model.markStart()
        model.frame = 399
        model.rate(.good)
        settle()
    }

    @Test func `dragging along the timeline moves through the recording`() {
        drag(from: 100, to: 600, at: Height.empty)

        #expect(abs(model.frame - 600) <= 1)
    }

    @Test func `clicking a part selects it`() {
        addPart()
        model.clear()
        settle()
        drag(from: 300, to: 300, at: Height.quality)

        #expect(model.selected?.range == 200 ..< 400)
        #expect(model.frame == 200)
    }

    @Test func `dragging an end moves it, in one step to undo`() {
        addPart()
        drag(from: 405, to: 505, at: Height.quality)

        #expect(abs((model.selected?.range.upperBound ?? 0) - 500) <= 1)
        model.undo()
        #expect(model.currentMarks.map(\.range) == [200 ..< 400])
    }

    @Test func `keys pressed while typing a note belong to the note`() throws {
        addPart()
        let field = try #require(window.contentView.flatMap(textField))
        window.makeFirstResponder(field)
        settle()
        let editor = try #require(window.fieldEditor(true, for: field) as? NSTextView)
        editor.insertText("big hop", replacementRange: NSRange(location: 0, length: 0))
        press("c", code: 8)

        #expect(model.currentMarks.count == 1)
        #expect(model.note.contains("big hop"))
    }

    private func textField(in view: NSView) -> NSTextField? {
        if let field = view as? NSTextField, field.isEditable { return field }
        return view.subviews.lazy.compactMap(textField).first
    }

    @Test func `the delete key deletes the selected mark`() {
        addPart()
        press("\u{7F}", code: 51)

        #expect(model.currentMarks.isEmpty)
    }

    @Test func `clicking a near miss selects it, and the delete key deletes it`() {
        addPart()
        model.addSpot(.nearMiss)
        model.clear()
        settle()
        drag(from: 399, to: 399, at: Height.spot)
        #expect(model.selected?.rating == .nearMiss)
        press("\u{7F}", code: 51)

        #expect(model.currentMarks.map(\.rating) == [.good])
    }

    @Test func `the delete button deletes a near miss`() throws {
        addPart()
        model.addSpot(.nearMiss)
        settle()
        let field = try #require(window.contentView.flatMap(textField))
        let row = field.convert(CGPoint(x: 0, y: field.bounds.midY), to: nil).y
        drag(from: 985, to: 985, at: row)

        #expect(model.currentMarks.map(\.rating) == [.good])
    }

    @Test func `the hint says that a mark can be deleted`() {
        let player = FootagePlayer(model: model, folder: FileManager.default.temporaryDirectory)

        #expect(MarkerView(player: player).hint.contains("Click a mark to change or delete it."))
    }

    @Test func `clicking a mark while typing a note gives the keys back to the marks`() throws {
        addPart()
        model.addSpot(.nearMiss)
        settle()
        drag(from: 300, to: 300, at: Height.quality)
        let field = try #require(window.contentView.flatMap(textField))
        let place = field.convert(CGPoint(x: field.bounds.midX, y: field.bounds.midY), to: nil)
        drag(from: place.x - 16, to: place.x - 16, at: place.y)
        press("n", code: 45)
        drag(from: 399, to: 399, at: Height.spot)
        #expect(model.selected?.rating == .nearMiss)
        press("\u{7F}", code: 51)

        #expect(model.currentMarks.map(\.rating) == [.good])
    }
}
