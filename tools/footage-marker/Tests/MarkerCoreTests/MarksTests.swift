import MarkerCore
import Testing

struct MarksTests {
    private let ride = Recording(id: "GX010001", media: "media/GX010001.mp4", frames: 100)

    private func ranges(_ marks: Marks, _ rating: Rating) -> [Range<Int>] {
        marks[ride].filter { $0.rating == rating }.map(\.range)
    }

    @Test func `a highlight can sit inside a good part`() {
        var marks = Marks()
        marks.add(.good, 0 ..< 100, in: ride)
        marks.add(.highlight, 20 ..< 30, in: ride)

        #expect(ranges(marks, .good) == [0 ..< 100])
        #expect(ranges(marks, .highlight) == [20 ..< 30])
    }

    @Test func `a bad part cuts a hole in a good one`() {
        var marks = Marks()
        marks.add(.good, 0 ..< 100, note: "Rocks", in: ride)
        marks.add(.bad, 40 ..< 50, in: ride)

        #expect(ranges(marks, .good) == [0 ..< 40, 50 ..< 100])
        #expect(ranges(marks, .bad) == [40 ..< 50])
        #expect(marks[ride].filter { $0.rating == .good }.allSatisfy { $0.note == "Rocks" })
        #expect(Set(marks[ride].map(\.id)).count == 3)
    }

    @Test func `marks stay in order of time and inside the recording`() {
        var marks = Marks()
        marks.add(.good, 60 ..< 500, in: ride)
        marks.add(.good, -5 ..< 10, in: ride)

        #expect(marks[ride].map(\.range) == [0 ..< 10, 60 ..< 100])
    }

    @Test func `an end stops at the next part, and never passes its own start`() throws {
        var marks = Marks()
        let addedFirst = marks.add(.good, 10 ..< 20, in: ride)
        let first = try #require(addedFirst)
        marks.add(.bad, 40 ..< 50, in: ride)

        marks.move(.end, of: first, to: 45, in: ride)
        #expect(marks.mark(first, in: ride)?.range == 10 ..< 40)
        marks.move(.end, of: first, to: 3, in: ride)
        #expect(marks.mark(first, in: ride)?.range == 10 ..< 11)
        marks.move(.start, of: first, to: -9, in: ride)
        #expect(marks.mark(first, in: ride)?.range == 0 ..< 11)
    }

    @Test func `a crash is one frame, moves whole, and is not added twice`() throws {
        var marks = Marks()
        let addedCrash = marks.add(.crash, 30 ..< 31, in: ride)
        let crash = try #require(addedCrash)
        let again = marks.add(.crash, 30 ..< 31, in: ride)
        #expect(again == crash)

        marks.move(.end, of: crash, to: 500, in: ride)
        #expect(marks[ride].map(\.range) == [99 ..< 100])
    }

    @Test func `changing the rating keeps the note`() throws {
        var marks = Marks()
        let addedId = marks.add(.good, 10 ..< 20, note: "Berms", in: ride)
        let id = try #require(addedId)
        let addedChanged = marks.rate(id, .highlight, in: ride)
        let changed = try #require(addedChanged)

        #expect(marks[ride].count == 1)
        #expect(marks.mark(changed, in: ride)?.rating == .highlight)
        #expect(marks.mark(changed, in: ride)?.note == "Berms")
    }
}
