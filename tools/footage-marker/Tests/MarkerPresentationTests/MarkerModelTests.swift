import Foundation
import MarkerCore
import MarkerPresentation
import Testing

@MainActor
struct MarkerModelTests {
    private final class Saver {
        var saved: [Marks] = []
        var error: (any Error)?
    }

    private struct DiskFull: LocalizedError {
        var errorDescription: String? { "The disk is full." }
    }

    private let saver = Saver()

    private func makeModel() throws -> MarkerModel {
        let recordings = ["one", "two", "three"].map { Recording(id: $0, media: "\($0).mp4", frames: 100) }
        return try MarkerModel(footage: Footage(title: "Ride", recordings: recordings), marks: Marks()) { [saver] in
            if let error = saver.error { throw error }
            saver.saved.append($0)
        }
    }

    @Test func `start, end, then a rating makes a part and saves it`() throws {
        let model = try makeModel()
        model.frame = 10
        model.markStart()
        model.frame = 19
        model.markEnd()
        model.frame = 50
        model.rate(.good)

        // The frame on screen at the end is part of it.
        #expect(model.currentMarks.map(\.range) == [10 ..< 20])
        #expect(model.selected?.rating == .good)
        #expect(model.pending == nil)
        #expect(saver.saved.count == 1)
    }

    @Test func `without an end, the part runs to the frame on screen`() throws {
        let model = try makeModel()
        model.frame = 10
        model.markStart()
        model.frame = 29
        model.rate(.highlight)

        #expect(model.currentMarks.map(\.range) == [10 ..< 30])
    }

    @Test func `a rating with no start and nothing selected does nothing`() throws {
        let model = try makeModel()
        model.markEnd()
        model.rate(.good)

        #expect(model.currentMarks.isEmpty)
        #expect(saver.saved.isEmpty)
    }

    @Test func `an end before the start is not a part`() throws {
        let model = try makeModel()
        model.frame = 30
        model.markStart()
        model.frame = 10
        model.markEnd()
        model.rate(.good)

        #expect(model.currentMarks.isEmpty)
    }

    @Test func `a rating changes the selected part`() throws {
        let model = try makeModel()
        model.rateWhole(.good)
        model.rate(.bad)

        #expect(model.currentMarks.map(\.rating) == [.bad])
        #expect(model.currentMarks.map(\.range) == [0 ..< 100])
    }

    @Test func `marks a crash on the frame on screen`() throws {
        let model = try makeModel()
        model.frame = 42
        model.addSpot(.crash)

        #expect(model.currentMarks.map(\.range) == [42 ..< 43])
    }

    @Test func `nudging an end shows the frame it moved to`() throws {
        let model = try makeModel()
        model.frame = 10
        model.markStart()
        model.frame = 19
        model.rate(.good)
        model.nudge(.end, by: 1)
        #expect(model.selected?.range == 10 ..< 21)
        #expect(model.frame == 20)
        model.nudge(.start, by: -1)
        #expect(model.selected?.range == 9 ..< 21)
        #expect(model.frame == 9)
    }

    @Test func `undo and redo go back to the recording they changed`() throws {
        let model = try makeModel()
        model.rateWhole(.good)
        model.go(to: 1)
        model.undo()
        #expect(model.index == 0)
        #expect(model.currentMarks.isEmpty)
        #expect(saver.saved.last == Marks())
        model.redo()
        #expect(model.currentMarks.count == 1)
    }

    @Test func `typing a note is one step to undo`() throws {
        let model = try makeModel()
        model.rateWhole(.good)
        for text in ["R", "Ro", "Rocks"] { model.note = text }
        #expect(model.note == "Rocks")
        model.undo()

        #expect(model.currentMarks.map(\.note) == [""])
    }

    @Test func `steps through the marks in order`() throws {
        let model = try makeModel()
        for frame in [70, 20] {
            model.frame = frame
            model.addSpot(.nearMiss)
        }
        model.frame = 0
        model.clear()
        model.selectNext()
        #expect(model.frame == 20)
        model.selectNext()
        #expect(model.frame == 70)
        model.selectPrevious()
        #expect(model.frame == 20)
    }

    @Test func `another recording starts afresh, and the ends stop`() throws {
        let model = try makeModel()
        model.frame = 10
        model.markStart()
        model.go(to: 1)
        #expect(model.frame == 0)
        #expect(model.start == nil)
        model.go(to: 9)
        #expect(model.index == 2)
    }

    @Test func `counts the recordings without marks`() throws {
        let model = try makeModel()
        #expect(model.left == 3)
        model.rateWhole(.bad)
        #expect(model.left == 2)
    }

    @Test func `says when a change was not saved`() throws {
        let model = try makeModel()
        saver.error = DiskFull()
        model.rateWhole(.good)
        #expect(model.saveError == "The disk is full.")
        saver.error = nil
        model.deleteSelected()
        #expect(model.saveError == nil)
        #expect(model.currentMarks.isEmpty)
    }
}
