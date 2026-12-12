import AuthenticationServices
import Foundation
import Security
import SwiftUI

@MainActor
final class AuthModel: ObservableObject {
    @Published private(set) var session: AuthSession?
    @Published private(set) var isSigningIn = false
    @Published private(set) var message = ""
    private var refreshTask: Task<AuthSession, Error>?

    init() {
        do {
            session = try Keychain.load()
        } catch {
            Keychain.delete()
            message = error.localizedDescription
        }
    }

    func signInWithGoogle(using webAuthentication: WebAuthenticationSession) async {
        isSigningIn = true
        message = ""
        do {
            let client = try APIClient()
            let callback = try await webAuthentication.authenticate(
                using: client.googleSignInURL(),
                callback: .customScheme(APIClient.callbackScheme),
                preferredBrowserSession: .shared,
                additionalHeaderFields: [:]
            )
            let signedIn = try await client.refresh(try Self.refreshToken(from: callback))
            try Keychain.save(signedIn)
            session = signedIn
        } catch ASWebAuthenticationSessionError.canceledLogin {
        } catch {
            message = error.localizedDescription
        }
        isSigningIn = false
    }

    private static func refreshToken(from callback: URL) throws -> String {
        var fragment = URLComponents()
        fragment.query = callback.fragment
        let query = URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems ?? []
        let items = (fragment.queryItems ?? []) + query
        if let token = items.first(where: { $0.name == "refresh_token" })?.value {
            return token
        }
        let reason = items.first { $0.name == "error_description" }?.value
        throw GoogleSignInError(description: reason ?? callback.absoluteString)
    }

    struct GoogleSignInError: LocalizedError {
        let description: String
        var errorDescription: String? { description }
    }

    func signOut() {
        Keychain.delete()
        session = nil
    }

    func validAccessToken() async throws -> String {
        guard let current = session else { throw SignedOutError() }
        if current.expiresAt > Date().addingTimeInterval(Self.refreshMarginSeconds) {
            return current.accessToken
        }
        let task = refreshTask ?? Task { try await APIClient().refresh(current.refreshToken) }
        refreshTask = task
        defer { refreshTask = nil }
        do {
            let refreshed = try await task.value
            if session == current {
                try Keychain.save(refreshed)
                session = refreshed
            }
            return refreshed.accessToken
        } catch let error as APIError where error.status == 401 {
            Keychain.delete()
            session = nil
            throw error
        }
    }

    struct SignedOutError: Error {}

    private static let refreshMarginSeconds: TimeInterval = 60
}

private enum Keychain {
    static func load() throws -> AuthSession? {
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query.merging([kSecReturnData as String: true]) { $1 } as CFDictionary, &item)
        switch (status, item) {
        case (errSecItemNotFound, _): return nil
        case (errSecSuccess, let data as Data): return try JSONDecoder().decode(AuthSession.self, from: data)
        default: throw NSError(domain: NSOSStatusErrorDomain, code: Int(status))
        }
    }

    static func save(_ session: AuthSession) throws {
        delete()
        let data = try JSONEncoder().encode(session)
        let status = SecItemAdd(query.merging([kSecValueData as String: data]) { $1 } as CFDictionary, nil)
        if status != errSecSuccess {
            throw NSError(domain: NSOSStatusErrorDomain, code: Int(status))
        }
    }

    static func delete() {
        SecItemDelete(query as CFDictionary)
    }

    private static let query: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "cat.fals.session",
    ]
}
