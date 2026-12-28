// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "StoryboardViewer",
    platforms: [.macOS(.v26)],
    targets: [
        .target(name: "StoryboardCore"),
        .target(
            name: "StoryboardPresentation",
            dependencies: ["StoryboardCore"],
            swiftSettings: [.defaultIsolation(MainActor.self)]
        ),
        .target(name: "StoryboardPlayback", dependencies: ["StoryboardCore"]),
        .executableTarget(
            name: "StoryboardViewer",
            dependencies: ["StoryboardCore", "StoryboardPlayback", "StoryboardPresentation"],
            swiftSettings: [.defaultIsolation(MainActor.self)]
        ),
        .testTarget(name: "StoryboardCoreTests", dependencies: ["StoryboardCore"]),
        .testTarget(
            name: "StoryboardPresentationTests",
            dependencies: ["StoryboardCore", "StoryboardPresentation"]
        ),
        .testTarget(
            name: "StoryboardPlaybackTests",
            dependencies: ["StoryboardCore", "StoryboardPlayback"],
            resources: [.copy("Fixtures")]
        ),
        .testTarget(
            name: "StoryboardViewerTests",
            dependencies: ["StoryboardCore", "StoryboardPlayback", "StoryboardPresentation", "StoryboardViewer"]
        ),
    ]
)
