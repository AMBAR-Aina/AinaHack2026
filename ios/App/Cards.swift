import SwiftUI

struct VerdictTally: View {
    let verdicts: [Verdict]
    var numberSize: CGFloat = 20

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 20) {
                ForEach(Self.order, id: \.self) { verdict in
                    HStack(spacing: 6) {
                        VerdictBadge(verdict: verdict, color: verdict.lightColor, size: numberSize * 0.9)
                        Text("\(count(verdict))")
                            .font(.system(size: numberSize, weight: .bold))
                            .monospacedDigit()
                            .foregroundStyle(Brand.ink)
                    }
                }
            }
            GeometryReader { geometry in
                HStack(spacing: 3) {
                    ForEach(Self.order.filter { count($0) > 0 }, id: \.self) { verdict in
                        Capsule()
                            .fill(verdict.lightColor)
                            .frame(width: segmentWidth(verdict, total: geometry.size.width))
                    }
                }
            }
            .frame(height: 6)
        }
        .accessibilityElement(children: .combine)
    }

    private func count(_ verdict: Verdict) -> Int {
        verdicts.filter { $0 == verdict }.count
    }

    private func segmentWidth(_ verdict: Verdict, total: CGFloat) -> CGFloat {
        let visibleSegments = Self.order.filter { count($0) > 0 }.count
        let available = total - CGFloat(visibleSegments - 1) * 3
        return available * CGFloat(count(verdict)) / CGFloat(verdicts.count)
    }

    private static let order: [Verdict] = [.red, .amber, .green]
}

struct SourceLink: View {
    let source: Source

    var body: some View {
        Link(destination: source.url) {
            Label(source.url.host() ?? source.title, systemImage: "arrow.up.right.square")
                .font(.caption)
                .foregroundStyle(Brand.ampollaAccent)
                .lineLimit(1)
        }
        .accessibilityLabel(source.title)
    }
}

struct PaperCard<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        content
            .padding(.vertical, 14)
            .padding(.horizontal, 16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.white, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(Brand.line))
    }
}
