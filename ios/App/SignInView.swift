import SwiftUI

struct SignInView: View {
    @ObservedObject var auth: AuthModel
    @State private var email = ""
    @State private var password = ""

    var body: some View {
        VStack(spacing: 12) {
            Spacer()
            Image("WordmarkOnLight")
                .resizable()
                .scaledToFit()
                .frame(height: 72)
                .accessibilityLabel("Falç")
            Spacer()
            field(systemImage: "envelope") {
                TextField("nom@correu.cat", text: $email)
                    .textContentType(.username)
                    .keyboardType(.emailAddress)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .accessibilityIdentifier("sign_in_email")
            }
            field(systemImage: "lock") {
                SecureField("••••••••", text: $password)
                    .textContentType(.password)
                    .accessibilityIdentifier("sign_in_password")
            }
            if !auth.message.isEmpty {
                Text(auth.message).font(.footnote).foregroundStyle(Verdict.red.lightColor)
            }
            Button {
                Task { await auth.signIn(email: email, password: password) }
            } label: {
                Group {
                    if auth.isSigningIn {
                        ProgressView().tint(.white)
                    } else {
                        Image(systemName: "arrow.right").font(.system(size: 20, weight: .semibold))
                    }
                }
                .foregroundStyle(.white)
                .frame(maxWidth: .infinity, minHeight: 56)
                .background(Brand.ampolla, in: RoundedRectangle(cornerRadius: 14))
            }
            .disabled(email.isEmpty || password.isEmpty || auth.isSigningIn)
            .accessibilityLabel("Entra")
            .accessibilityIdentifier("sign_in_button")
            .padding(.top, 12)
        }
        .padding(.horizontal, 32)
        .padding(.bottom, 48)
        .background(Brand.paper.ignoresSafeArea())
    }

    private func field(systemImage: String, @ViewBuilder input: () -> some View) -> some View {
        HStack(spacing: 12) {
            Image(systemName: systemImage).foregroundStyle(Brand.grey).frame(width: 20)
            input().font(.system(size: 16)).foregroundStyle(Brand.ink)
        }
        .padding(.horizontal, 16)
        .frame(height: 56)
        .background(.white, in: RoundedRectangle(cornerRadius: 14))
        .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(Brand.line))
    }
}
