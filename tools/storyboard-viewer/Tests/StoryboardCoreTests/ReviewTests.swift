import Foundation
@testable import StoryboardCore
import Testing

struct ReviewTests {
    private let one = shot("one", alternatives: ["one-b", "one-c"])

    @Test func `starts with the planned clip and no opinion`() {
        let review = Review()

        #expect(review.chosenClip(for: one).id == "one-a")
        #expect(review.opinion(of: "one-a", in: one) == nil)
    }

    @Test func `remembers a dislike and its reason`() {
        var review = Review()
        review.set(Opinion(verdict: .dislike, reason: .tooSimilar), of: "one-a", in: one)

        #expect(review.opinion(of: "one-a", in: one) == Opinion(verdict: .dislike, reason: .tooSimilar))
    }

    @Test func `choosing an alternative likes it and keeps the first dislike`() {
        var review = Review()
        review.set(Opinion(verdict: .dislike, reason: .dull), of: "one-a", in: one)
        review.choose("one-b", in: one)

        #expect(review.chosenClip(for: one).id == "one-b")
        #expect(review.opinion(of: "one-b", in: one)?.verdict == .like)
        #expect(review.opinion(of: "one-a", in: one)?.reason == .dull)
    }

    @Test func `ignores a choice that is not offered for the shot`() {
        var review = Review()
        review.choose("missing", in: one)

        #expect(review.chosenClip(for: one).id == "one-a")
    }

    @Test func `an opinion can be cleared`() {
        var review = Review()
        review.set(Opinion(verdict: .like), of: "one-a", in: one)
        review.set(nil, of: "one-a", in: one)

        #expect(review.opinion(of: "one-a", in: one) == nil)
    }

    @Test func `falls back to the planned clip when the chosen one is gone`() {
        var review = Review()
        review.choose("one-b", in: one)

        #expect(review.chosenClip(for: shot("one")).id == "one-a")
    }
}

struct ReviewFileTests {
    private let one = shot("one", alternatives: ["one-b"])

    @Test func `a missing file is an empty review`() throws {
        #expect(try ReviewFile(folder: temporaryFolder()).load() == Review())
    }

    @Test func `saves and loads everything`() throws {
        let file = try ReviewFile(folder: temporaryFolder())
        var review = Review()
        review.set(Opinion(verdict: .dislike, reason: .badPicture), of: "one-a", in: one)
        review.choose("one-b", in: one)
        review.setNote("Hold it longer", for: one)
        try file.save(review)

        #expect(try file.load() == review)
    }

    @Test func `writes plain words an agent can read`() throws {
        let folder = try temporaryFolder()
        var review = Review()
        review.set(Opinion(verdict: .dislike, reason: .wrongMoment), of: "one-a", in: one)
        try ReviewFile(folder: folder).save(review)
        let text = try String(contentsOf: folder.appending(path: "review.json"), encoding: .utf8)

        #expect(text.contains("\"dislike\""))
        #expect(text.contains("\"wrong moment\""))
    }

    @Test func `a damaged file is an error, not an empty review`() throws {
        let folder = try temporaryFolder()
        try Data("not json".utf8).write(to: folder.appending(path: "review.json"))

        #expect(throws: ReviewFileError.damaged) { try ReviewFile(folder: folder).load() }
    }
}
