public enum Rating: String, CaseIterable, Codable, Sendable {
    case good, highlight, bad, crash
    case nearMiss = "near miss"

    /// Marks in the same lane never overlap. A highlight can sit inside a good part.
    public enum Lane: Sendable {
        case quality, highlight, spot
    }

    public var lane: Lane {
        switch self {
        case .good, .bad: .quality
        case .highlight: .highlight
        case .crash, .nearMiss: .spot
        }
    }
}

/// A rated part of a recording. Crashes and near misses are one frame long.
public struct Mark: Equatable, Identifiable, Sendable {
    public let id: Int
    public let rating: Rating
    public var range: Range<Int>
    public var note = ""
}

public enum Boundary: Sendable {
    case start, end
}

/// Everything marked so far, by recording and in order of time.
public struct Marks: Equatable, Sendable {
    private var marks: [Recording.ID: [Mark]] = [:]

    public init() {}

    public subscript(recording: Recording) -> [Mark] {
        marks[recording.id] ?? []
    }

    public func mark(_ id: Mark.ID, in recording: Recording) -> Mark? {
        self[recording].first { $0.id == id }
    }

    /// Adds a mark, replacing whatever it covers in its lane. Nothing is added outside the recording.
    @discardableResult
    public mutating func add(
        _ rating: Rating, _ range: Range<Int>, note: String = "", in recording: Recording
    ) -> Mark.ID? {
        let range = range.clamped(to: 0 ..< recording.frames)
        guard !range.isEmpty else { return nil }
        var list = self[recording]
        if rating.lane == .spot {
            if let same = list.first(where: { $0.rating == rating && $0.range == range }) { return same.id }
        } else {
            list = list.flatMap { mark in
                mark.rating.lane == rating.lane ? pieces(of: mark, outside: range) : [mark]
            }
        }
        var next = (list.map(\.id).max() ?? 0) + 1
        // A mark cut in two leaves two pieces with one id.
        var seen = Set<Mark.ID>()
        list = list.map { mark in
            guard !seen.insert(mark.id).inserted else { return mark }
            defer { next += 1 }
            return Mark(id: next, rating: mark.rating, range: mark.range, note: mark.note)
        }
        list.append(Mark(id: next, rating: rating, range: range, note: note))
        store(list, in: recording)
        return next
    }

    /// Changes a rating. The mark gets a new id.
    public mutating func rate(_ id: Mark.ID, _ rating: Rating, in recording: Recording) -> Mark.ID? {
        guard let mark = mark(id, in: recording) else { return nil }
        remove(id, in: recording)
        return add(rating, mark.range, note: mark.note, in: recording)
    }

    /// Moves one end of a mark, as far as its neighbors allow. A crash or near miss moves whole.
    public mutating func move(_ edge: Boundary, of id: Mark.ID, to frame: Int, in recording: Recording) {
        guard let range = range(moving: edge, of: id, to: frame, in: recording) else { return }
        change(id, in: recording) { $0.range = range }
    }

    /// Where a mark would be after moving one end.
    public func range(moving edge: Boundary, of id: Mark.ID, to frame: Int, in recording: Recording) -> Range<Int>? {
        guard let mark = mark(id, in: recording) else { return nil }
        if mark.rating.lane == .spot {
            let spot = min(max(frame, 0), recording.frames - 1)
            return spot ..< spot + 1
        }
        let neighbors = self[recording].filter { $0.rating.lane == mark.rating.lane && $0.id != id }.map(\.range)
        switch edge {
        case .start:
            let lowest = neighbors.map(\.upperBound).filter { $0 <= mark.range.lowerBound }.max() ?? 0
            return min(max(frame, lowest), mark.range.upperBound - 1) ..< mark.range.upperBound
        case .end:
            let highest = neighbors.map(\.lowerBound).filter { $0 >= mark.range.upperBound }.min() ?? recording.frames
            return mark.range.lowerBound ..< max(min(frame, highest), mark.range.lowerBound + 1)
        }
    }

    public mutating func setNote(_ note: String, of id: Mark.ID, in recording: Recording) {
        change(id, in: recording) { $0.note = note }
    }

    public mutating func remove(_ id: Mark.ID, in recording: Recording) {
        store(self[recording].filter { $0.id != id }, in: recording)
    }

    // MARK: - Storing

    private mutating func change(_ id: Mark.ID, in recording: Recording, _ change: (inout Mark) -> Void) {
        store(self[recording].map { mark in
            var mark = mark
            if mark.id == id { change(&mark) }
            return mark
        }, in: recording)
    }

    private mutating func store(_ list: [Mark], in recording: Recording) {
        marks[recording.id] = list.isEmpty ? nil : list.sorted {
            ($0.range.lowerBound, $0.id) < ($1.range.lowerBound, $1.id)
        }
    }

    private func pieces(of mark: Mark, outside range: Range<Int>) -> [Mark] {
        guard mark.range.overlaps(range) else { return [mark] }
        return [
            mark.range.lowerBound ..< max(mark.range.lowerBound, range.lowerBound),
            min(mark.range.upperBound, range.upperBound) ..< mark.range.upperBound,
        ].filter { !$0.isEmpty }.map { Mark(id: mark.id, rating: mark.rating, range: $0, note: mark.note) }
    }
}
