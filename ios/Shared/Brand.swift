import SwiftUI

enum Brand {
    static let paper = Color(hex: 0xF6F5F1)
    static let line = Color(hex: 0xE2E0DA)
    static let ink = Color(hex: 0x141414)
    static let grey = Color(hex: 0x6B6A66)
    static let ampolla = Color(hex: 0x173F33)
    static let ampollaAccent = Color(hex: 0x2F6B55)
    static let pixelOff = Color(hex: 0x4A4A48)
}

extension Color {
    init(hex: UInt32) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255
        )
    }
}

extension Verdict {
    var lightColor: Color {
        switch self {
        case .red: Color(hex: 0xE5484D)
        case .amber: Color(hex: 0xE08A1E)
        case .green: Color(hex: 0x2E9E6E)
        }
    }

    var videoColor: Color {
        switch self {
        case .red: Color(hex: 0xE5484D)
        case .amber: Color(hex: 0xF0A23B)
        case .green: Color(hex: 0x35B37E)
        }
    }

    var title: String {
        switch self {
        case .red: "No t'ho creguis"
        case .amber: "Compte"
        case .green: "Pots creure-t'ho"
        }
    }

    var symbolName: String {
        switch self {
        case .red: "xmark.circle.fill"
        case .amber: "exclamationmark.circle.fill"
        case .green: "checkmark.circle.fill"
        }
    }
}
