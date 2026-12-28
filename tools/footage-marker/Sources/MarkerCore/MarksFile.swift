import Foundation

public enum MarksFileError: Error, LocalizedError {
    case damaged
    case unknownRecording(String)

    public var errorDescription: String? {
        switch self {
        case .damaged:
            "Its marks.json, which holds your marks, is damaged. It has not been changed."
        case let .unknownRecording(name):
            "Its marks.json has marks for “\(name)”, which is not in the folder. It has not been changed."
        }
    }
}

private struct MarkEntry: Codable {
    let rating: Rating
    let start: Double
    let end: Double
    let note: String
}

private struct MarksContents: Codable {
    let recordings: [String: [MarkEntry]]
}

/// `marks.json`, the only file the app writes. Times are seconds into the original recording.
public struct MarksFile: Sendable {
    private let url: URL

    public init(folder: URL) {
        url = folder.appending(path: "marks.json")
    }

    public func load(for footage: Footage) throws -> Marks {
        guard FileManager.default.fileExists(atPath: url.path(percentEncoded: false)) else { return Marks() }
        let data = try Data(contentsOf: url)
        guard let contents = try? JSONDecoder().decode(MarksContents.self, from: data)
        else { throw MarksFileError.damaged }
        var marks = Marks()
        for (name, entries) in contents.recordings {
            guard let recording = footage.recordings.first(where: { $0.id == name }) else {
                throw MarksFileError.unknownRecording(name)
            }
            for entry in entries {
                let start = recording.frame(atSeconds: entry.start), end = recording.frame(atSeconds: entry.end)
                guard start < end, marks.add(entry.rating, start ..< end, note: entry.note, in: recording) != nil
                else { throw MarksFileError.damaged }
            }
        }
        return marks
    }

    public func save(_ marks: Marks, for footage: Footage) throws {
        var recordings: [String: [MarkEntry]] = [:]
        for recording in footage.recordings where !marks[recording].isEmpty {
            func seconds(_ frame: Int) -> Double { (recording.seconds(atFrame: frame) * 1000).rounded() / 1000 }
            recordings[recording.id] = marks[recording].map {
                MarkEntry(
                    rating: $0.rating, start: seconds($0.range.lowerBound), end: seconds($0.range.upperBound),
                    note: $0.note
                )
            }
        }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(MarksContents(recordings: recordings)).write(to: url, options: .atomic)
    }
}
