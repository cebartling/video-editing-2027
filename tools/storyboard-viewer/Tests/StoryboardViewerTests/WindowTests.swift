import AppKit
import StoryboardCore
import StoryboardPresentation
@testable import StoryboardViewer
import SwiftUI
import Testing

/// A test run is never the active app, and a view there normally ignores clicks.
private final class ClickableView<Content: View>: NSHostingView<Content> {
    override func acceptsFirstMouse(for _: NSEvent?) -> Bool { true }
}

/// Sends real mouse and key events to the window, because the keys have no other way in.
@MainActor
struct WindowTests {
    private static let size = CGSize(width: 1100, height: 900)
    private static let right = "\u{F703}", left = "\u{F702}", above = "\u{F700}", below = "\u{F701}"
    private let model: StoryboardModel
    private let window: NSWindow

    init() throws {
        let shots = ["one", "two", "three"].map { id in
            Shot(
                id: id, part: "Part", why: "", caption: "", frames: 120,
                clip: Clip(id: id, title: id, kind: .gopro, media: "missing.mp4"), alternatives: []
            )
        }
        model = try StoryboardModel(storyboard: Storyboard(title: "Ride", shots: shots), review: Review()) { _ in }
        let player = StoryboardPlayer(model: model, folder: FileManager.default.temporaryDirectory)
        window = NSWindow(
            contentRect: CGRect(origin: .zero, size: Self.size), styleMask: [.titled], backing: .buffered, defer: false
        )
        window.isReleasedWhenClosed = false
        window.contentView = ClickableView(rootView: StoryboardView(player: player))
        window.orderFrontRegardless()
        settle()
    }

    private func settle() {
        RunLoop.main.run(until: .now + 0.15)
    }

    private func press(_ characters: String, code: UInt16, shift: Bool = false, isRepeat: Bool = false) {
        for type in isRepeat ? [NSEvent.EventType.keyDown] : [.keyDown, .keyUp] {
            guard let event = NSEvent.keyEvent(
                with: type, location: .zero, modifierFlags: shift ? .shift : [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil,
                characters: characters, charactersIgnoringModifiers: characters, isARepeat: isRepeat, keyCode: code
            ) else { return }
            window.sendEvent(event)
        }
        settle()
    }

    private func click(across: Double, fromTop: Double) {
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            guard let event = NSEvent.mouseEvent(
                with: type, location: CGPoint(x: across, y: Self.size.height - fromTop), modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil,
                eventNumber: 0, clickCount: 1, pressure: 1
            ) else { return }
            window.sendEvent(event)
        }
        settle()
    }

    @Test func `the arrow keys move between shots`() {
        press(Self.right, code: 124)
        press(Self.below, code: 125)
        #expect(model.currentIndex == 2)
        press(Self.left, code: 123)
        press(Self.above, code: 126)
        #expect(model.currentIndex == 0)
    }

    @Test func `the keys still work after clicking the video`() {
        click(across: Self.size.width / 2, fromTop: 200)
        press(Self.right, code: 124)

        #expect(model.currentIndex == 1)
    }

    @Test func `the rating keys are the same as in the footage marker`() {
        press("g", code: 5)
        #expect(model.currentOpinion?.verdict == .like)
        press("b", code: 11)
        #expect(model.currentOpinion?.verdict == .dislike)
        press("d", code: 2)
        #expect(model.currentOpinion == nil)
    }

    @Test func `holding a rating key answers only once`() {
        press("g", code: 5)
        press("g", code: 5, isRepeat: true)

        #expect(model.currentOpinion?.verdict == .like)
    }

    @Test func `the speed keys are the same as in the footage marker`() {
        press("l", code: 37)
        #expect(model.rate == 2)
        press("k", code: 40)
        #expect(model.rate == 0)
        press("j", code: 38)
        #expect(model.rate == -1)
        press("L", code: 37, shift: true)
        #expect(model.rate == 0.5)
    }

    @Test func `stepping one frame pauses on the shot`() {
        press(".", code: 47)

        #expect(model.rate == 0)
        #expect(model.currentIndex == 0)
    }

    @Test func `keys pressed while typing a note belong to the note, until another shot is shown`() throws {
        let field = try #require(window.contentView.flatMap(textField))
        window.makeFirstResponder(field)
        settle()
        let editor = try #require(window.fieldEditor(true, for: field) as? NSTextView)
        editor.insertText("big hop", replacementRange: NSRange(location: 0, length: 0))
        press("g", code: 5)
        #expect(model.currentOpinion == nil)
        #expect(model.note.contains("big hop"))

        model.next()
        settle()
        press("g", code: 5)
        #expect(model.currentOpinion?.verdict == .like)
    }

    private func textField(in view: NSView) -> NSTextField? {
        if let field = view as? NSTextField, field.isEditable { return field }
        return view.subviews.lazy.compactMap(textField).first
    }
}
