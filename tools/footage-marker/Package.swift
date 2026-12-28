// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "FootageMarker",
    platforms: [.macOS(.v26)],
    targets: [
        .target(name: "MarkerCore"),
        .target(
            name: "MarkerPresentation",
            dependencies: ["MarkerCore"],
            swiftSettings: [.defaultIsolation(MainActor.self)]
        ),
        .executableTarget(
            name: "FootageMarker",
            dependencies: ["MarkerCore", "MarkerPresentation"],
            swiftSettings: [.defaultIsolation(MainActor.self)]
        ),
        .testTarget(name: "MarkerCoreTests", dependencies: ["MarkerCore"]),
        .testTarget(name: "MarkerPresentationTests", dependencies: ["MarkerCore", "MarkerPresentation"]),
        .testTarget(
            name: "FootageMarkerTests",
            dependencies: ["FootageMarker", "MarkerCore", "MarkerPresentation"]
        ),
    ]
)
