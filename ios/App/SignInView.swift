import SwiftUI

struct SignInView: View {
    @ObservedObject var auth: AuthModel
    @Environment(\.webAuthenticationSession) private var webAuthentication

    var body: some View {
        VStack(spacing: 12) {
            Spacer()
            Image("WordmarkOnLight")
                .resizable()
                .scaledToFit()
                .frame(height: 72)
                .accessibilityLabel("Falç")
            Spacer()
            if !auth.message.isEmpty {
                Text(auth.message).font(.footnote).foregroundStyle(Verdict.red.lightColor)
            }
            Button {
                Task { await auth.signInWithGoogle(using: webAuthentication) }
            } label: {
                Group {
                    if auth.isSigningIn {
                        ProgressView().tint(Brand.ink)
                    } else {
                        Text("Entra amb Google").font(.system(size: 17, weight: .semibold))
                    }
                }
                .foregroundStyle(Brand.ink)
                .frame(maxWidth: .infinity, minHeight: 56)
                .background(.white, in: RoundedRectangle(cornerRadius: 14))
                .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(Brand.line))
            }
            .disabled(auth.isSigningIn)
            .accessibilityIdentifier("sign_in_google")
        }
        .padding(.horizontal, 32)
        .padding(.bottom, 48)
        .background(Brand.paper.ignoresSafeArea())
    }
}
