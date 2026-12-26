import Foundation
@testable import StoryboardCore
import Testing

struct StoryboardTests {
    @Test func `reads the file written by storyboard-prep`() throws {
        let json = """
        {"title": "A ride", "shots": [{"id": "climb", "part": "The climb", "why": "Shows the effort",
          "caption": "Up we go", "frames": 48,
          "clip": {"id": "a", "title": "Pushing", "kind": "gopro", "media": "media/a.mp4"},
          "alternatives": [{"id": "b", "title": "Resting", "kind": "photo", "media": "media/b.mp4"}]}]}
        """
        let storyboard = try Storyboard(json: Data(json.utf8))

        #expect(storyboard.title == "A ride")
        #expect(storyboard.shots[0].caption == "Up we go")
        #expect(storyboard.shots[0].choices.map(\.id) == ["a", "b"])
        #expect(storyboard.shots[0].choices[1].kind == .photo)
    }

    @Test func `reads the handle and the music`() throws {
        let json = """
        {"title": "A ride", "handle": 6, "music": "media/song.m4a", "shots": [{"id": "climb", "part": "", "why": "",
          "caption": "", "frames": 48, "alternatives": [],
          "clip": {"id": "a", "title": "", "kind": "gopro", "media": "media/a.mp4"}}]}
        """
        let storyboard = try Storyboard(json: Data(json.utf8))

        #expect(storyboard.handle == 6)
        #expect(storyboard.music == "media/song.m4a")
    }

    @Test func `an older storyboard has straight cuts and no music`() throws {
        let storyboard = try Storyboard(title: "", shots: [shot("one")])

        #expect(storyboard.handle == 0)
        #expect(storyboard.music == nil)
    }

    @Test func `rejects a shot too short for its dissolves`() {
        #expect(throws: StoryboardError.tooShortToDissolve("one")) {
            try Storyboard(title: "", shots: [shot("one", frames: 11)], handle: 6)
        }
    }

    @Test func `rejects a negative handle`() {
        #expect(throws: StoryboardError.negativeHandle) {
            try Storyboard(title: "", shots: [shot("one")], handle: -1)
        }
    }

    @Test func `rejects a storyboard with no shots`() {
        #expect(throws: StoryboardError.noShots) { try Storyboard(title: "", shots: []) }
    }

    @Test func `rejects two shots with the same id`() {
        #expect(throws: StoryboardError.duplicateShot("one")) {
            try Storyboard(title: "", shots: [shot("one"), shot("one")])
        }
    }

    @Test func `rejects two choices with the same id in one shot`() {
        #expect(throws: StoryboardError.duplicateClip(shot: "one", clip: "one-a")) {
            try Storyboard(title: "", shots: [shot("one", alternatives: ["one-a"])])
        }
    }

    @Test func `rejects a shot with no length`() {
        #expect(throws: StoryboardError.emptyShot("one")) {
            try Storyboard(title: "", shots: [shot("one", frames: 0)])
        }
    }

    @Test func `groups neighboring shots into parts`() throws {
        let storyboard = try Storyboard(
            title: "", shots: [shot("a", part: "One"), shot("b", part: "One"), shot("c", part: "Two")]
        )

        #expect(storyboard.parts == [Part(name: "One", shots: 0 ..< 2), Part(name: "Two", shots: 2 ..< 3)])
    }
}
