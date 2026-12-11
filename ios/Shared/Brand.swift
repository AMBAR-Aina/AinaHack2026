import SwiftUI

// Colours from Brand/tokens/tokens.css; DESIGN.md section 3.
enum Brand {
    static let paper = Color(hex: 0xF6F5F1)
    static let paper2 = Color(hex: 0xEFEEE9)
    static let line = Color(hex: 0xE2E0DA)
    static let ink = Color(hex: 0x141414)
    static let grey = Color(hex: 0x6B6A66)
    static let ampolla = Color(hex: 0x173F33)
    static let ampolla3 = Color(hex: 0x0E2A21)
    static let fusta = Color(hex: 0xC8742A)
    static let fustaDark = Color(hex: 0x8C4D17)
    static let unlitLight = Color(hex: 0x3A3A3A)
    static let glass = Color(hex: 0x141414).opacity(0.9)
    static let pill = Color(hex: 0x141414).opacity(0.72)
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
    var title: String {
        switch self {
        case .red: "No t'ho creguis · Fals"
        case .amber: "Compte · Enganyós"
        case .green: "Pots creure-t'ho · Cert"
        }
    }

    // Verdict colours on top of video: the Live Activity and the overlay preview are dark.
    var videoColor: Color {
        switch self {
        case .red: Color(hex: 0xE5484D)
        case .amber: Color(hex: 0xF0A23B)
        case .green: Color(hex: 0x35B37E)
        }
    }

    var assetSuffix: String {
        switch self {
        case .red: "fals"
        case .amber: "enganyos"
        case .green: "cert"
        }
    }
}

extension DisplayState {
    var pixelLightAsset: String {
        switch self {
        case .hidden, .listening: "PixelLight-escoltant"
        case .verdict(let verdict, _, _): "PixelLight-\(verdict.assetSuffix)"
        }
    }

    var semaphoreAsset: String {
        switch self {
        case .hidden, .listening: "Semaphore-escoltant"
        case .verdict(let verdict, _, _): "Semaphore-\(verdict.assetSuffix)"
        }
    }
}
