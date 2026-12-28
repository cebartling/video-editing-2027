import MarkerCore
import Observation

/// The state behind the window: which frame is on screen, and what has been marked.
@Observable
public final class MarkerModel {
    private struct Step {
        let marks: Marks
        let index: Int
    }

    public let footage: Footage
    public private(set) var marks: Marks
    public private(set) var index = 0
    /// The frame on screen.
    public var frame = 0
    public private(set) var selection: Mark.ID?
    /// Where the next part starts, and the frame after its last one.
    public private(set) var start: Int?
    public private(set) var end: Int?
    public private(set) var saveError: String?

    private var undoSteps: [Step] = []
    private var redoSteps: [Step] = []
    /// The mark whose note is being typed, so that a whole note is one step to undo.
    private var typing: Mark.ID?
    private let save: (Marks) throws -> Void

    public init(footage: Footage, marks: Marks, save: @escaping (Marks) throws -> Void) {
        self.footage = footage
        self.marks = marks
        self.save = save
    }

    // MARK: - What is on screen

    public var recording: Recording {
        footage.recordings[index]
    }

    public var currentMarks: [Mark] {
        marks[recording]
    }

    public var selected: Mark? {
        selection.flatMap { marks.mark($0, in: recording) }
    }

    /// The part that a rating would make. Without an end, it runs to the frame on screen.
    public var pending: Range<Int>? {
        guard let start else { return nil }
        let end = end ?? frame + 1
        return start < end ? start ..< end : nil
    }

    /// How many recordings have no marks.
    public var left: Int {
        footage.recordings.count { marks[$0].isEmpty }
    }

    public var canUndo: Bool { !undoSteps.isEmpty }
    public var canRedo: Bool { !redoSteps.isEmpty }

    // MARK: - Moving around

    public func go(to index: Int) {
        let index = min(max(index, 0), footage.recordings.count - 1)
        guard index != self.index else { return }
        self.index = index
        frame = 0
        clear()
    }

    /// Selects a mark and shows its first frame.
    public func select(_ id: Mark.ID) {
        guard let mark = marks.mark(id, in: recording) else { return }
        clear()
        selection = id
        frame = mark.range.lowerBound
    }

    public func selectNext() {
        let following = selected.flatMap { selected in
            currentMarks.firstIndex(of: selected).map { currentMarks.dropFirst($0 + 1) }
        } ?? currentMarks.drop { $0.range.lowerBound < frame }
        if let mark = following.first { select(mark.id) }
    }

    public func selectPrevious() {
        let earlier = selected.flatMap { selected in
            currentMarks.firstIndex(of: selected).map { currentMarks.prefix($0) }
        } ?? currentMarks.prefix { $0.range.lowerBound < frame }
        if let mark = earlier.last { select(mark.id) }
    }

    /// Forgets the selection and any unfinished part.
    public func clear() {
        selection = nil
        start = nil
        end = nil
        typing = nil
    }

    // MARK: - Marking

    public func markStart() {
        selection = nil
        start = frame
    }

    /// The frame on screen is the last one of the part.
    public func markEnd() {
        guard start != nil else { return }
        end = frame + 1
    }

    /// Rates the part between the start and the end, or changes the rating of the selected one.
    public func rate(_ rating: Rating) {
        if start != nil {
            guard let pending else { return }
            add(rating, pending)
        } else if let selected, selected.rating != rating {
            update { selection = $0.rate(selected.id, rating, in: recording) }
        }
    }

    public func rateWhole(_ rating: Rating) {
        add(rating, 0 ..< recording.frames)
    }

    /// Marks a crash or a near miss on the frame on screen.
    public func addSpot(_ rating: Rating) {
        add(rating, frame ..< frame + 1)
    }

    /// Moves an end of the selected mark, and shows the frame it moved to.
    public func move(_ edge: Boundary, to frame: Int) {
        guard let selected else { return }
        update { $0.move(edge, of: selected.id, to: frame, in: recording) }
        guard let range = self.selected?.range else { return }
        self.frame = edge == .start ? range.lowerBound : range.upperBound - 1
    }

    public func nudge(_ edge: Boundary, by frames: Int) {
        guard let range = selected?.range else { return }
        move(edge, to: (edge == .start ? range.lowerBound : range.upperBound) + frames)
    }

    public func deleteSelected() {
        guard let selected else { return }
        update { $0.remove(selected.id, in: recording) }
        selection = nil
    }

    public var note: String {
        get { selected?.note ?? "" }
        set {
            guard let selected, newValue != selected.note else { return }
            update(typing: selected.id) { $0.setNote(newValue, of: selected.id, in: recording) }
        }
    }

    private func add(_ rating: Rating, _ range: Range<Int>) {
        clear()
        update { selection = $0.add(rating, range, in: recording) }
    }

    // MARK: - Changing and saving

    public func undo() {
        restore(from: &undoSteps, keepingIn: &redoSteps)
    }

    public func redo() {
        restore(from: &redoSteps, keepingIn: &undoSteps)
    }

    private func restore(from steps: inout [Step], keepingIn others: inout [Step]) {
        guard let step = steps.popLast() else { return }
        others.append(Step(marks: marks, index: step.index))
        go(to: step.index)
        clear()
        marks = step.marks
        store()
    }

    private func update(typing id: Mark.ID? = nil, _ change: (inout Marks) -> Void) {
        var changed = marks
        change(&changed)
        guard changed != marks else { return }
        if id == nil || id != typing { undoSteps.append(Step(marks: marks, index: index)) }
        typing = id
        redoSteps = []
        marks = changed
        store()
    }

    private func store() {
        do {
            try save(marks)
            saveError = nil
        } catch {
            saveError = error.localizedDescription
        }
    }
}
