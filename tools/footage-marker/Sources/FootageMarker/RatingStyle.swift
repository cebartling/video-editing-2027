import MarkerCore
import SwiftUI

extension Rating {
    var title: String { rawValue.capitalized }

    var color: Color {
        switch self {
        case .good: .green
        case .highlight: .yellow
        case .bad: .red
        case .crash: .purple
        case .nearMiss: .orange
        }
    }

    var symbol: String {
        switch self {
        case .good: "hand.thumbsup.fill"
        case .highlight: "star.fill"
        case .bad: "hand.thumbsdown.fill"
        case .crash: "bandage.fill"
        case .nearMiss: "exclamationmark.triangle.fill"
        }
    }

    var key: String {
        switch self {
        case .good: "G"
        case .highlight: "H"
        case .bad: "B"
        case .crash: "C"
        case .nearMiss: "N"
        }
    }
}
