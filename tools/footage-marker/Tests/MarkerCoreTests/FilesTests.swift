import Foundation
import MarkerCore
import Testing

struct FilesTests {
    private let folder: URL
    private let footage: Footage

    init() throws {
        folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data("""
        {"title": "Ride", "recordings": [
          {"id": "GX010001", "media": "media/GX010001.mp4", "frames": 2400, "frame_duration": 1001, "timescale": 24000}
        ]}
        """.utf8).write(to: folder.appending(path: "footage.json"))
        footage = try Footage(folder: folder)
    }

    private var ride: Recording { footage.recordings[0] }

    @Test func `knows when each frame is`() {
        #expect(abs(ride.seconds(atFrame: 24) - 1.001) < 0.0001)
        #expect(ride.frame(atSeconds: 1.001) == 24)
        #expect(ride.framesPerSecond == 24)
        #expect(ride.clock(atFrame: 1682) == "1:10.15")
    }

    @Test func `a folder without recordings is an error`() throws {
        try Data(#"{"title": "Ride", "recordings": []}"#.utf8).write(to: folder.appending(path: "footage.json"))

        #expect(throws: FootageError.empty) { try Footage(folder: folder) }
    }

    @Test func `a missing file means no marks yet`() throws {
        #expect(try MarksFile(folder: folder).load(for: footage) == Marks())
    }

    @Test func `every frame survives saving and loading`() throws {
        let file = MarksFile(folder: folder)
        var marks = Marks()
        for frame in stride(from: 0, to: 2400, by: 7) { marks.add(.nearMiss, frame ..< frame + 1, in: ride) }
        marks.add(.good, 11 ..< 1999, note: "Rocks", in: ride)
        try file.save(marks, for: footage)

        // The file has no ids, because nothing outside the app needs them.
        let loaded = try file.load(for: footage)
        #expect(loaded[ride].map(\.rating) == marks[ride].map(\.rating))
        #expect(loaded[ride].map(\.range) == marks[ride].map(\.range))
        #expect(loaded[ride].map(\.note) == marks[ride].map(\.note))
    }

    @Test func `writes seconds and plain words`() throws {
        var marks = Marks()
        marks.add(.nearMiss, 24 ..< 25, in: ride)
        try MarksFile(folder: folder).save(marks, for: footage)
        let text = try String(contentsOf: folder.appending(path: "marks.json"), encoding: .utf8)

        #expect(text.contains("\"near miss\""))
        #expect(text.contains("1.001"))
        #expect(text.contains("GX010001"))
    }

    @Test(arguments: ["not json", #"{"recordings": {"GX019999": []}}"#])
    func `a file it cannot use is an error, and is not changed`(text: String) throws {
        let url = folder.appending(path: "marks.json")
        try Data(text.utf8).write(to: url)

        #expect(throws: MarksFileError.self) { try MarksFile(folder: folder).load(for: footage) }
        #expect(try String(contentsOf: url, encoding: .utf8) == text)
    }
}
