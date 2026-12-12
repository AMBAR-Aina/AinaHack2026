.PHONY: setup check check-agent-files check-workflows check-no-escape-hatches check-backend check-frontend check-android check-ios fix dev-api dev-web benchmark android-apk ios-ipa ios-testflight testers testers-remove repo-bootstrap

setup:
	uv sync --all-packages
	cd frontend && pnpm install
	git config core.hooksPath .githooks

check: check-agent-files check-workflows check-no-escape-hatches check-backend check-frontend

check-agent-files:
	git ls-files -z '*AGENTS.md' '*CLAUDE.md' | LC_ALL=C xargs -0 awk -f .github/agent-files.awk

check-workflows:
	uv run actionlint

check-no-escape-hatches:
	! git grep -nE '@ts-(expect-error|nocheck)|biome-ignore' -- '*.ts' '*.tsx'

check-backend:
	uv run ruff format --check
	uv run ruff check
	uv run mypy backend/src
	uv run lint-imports

check-frontend:
	cd frontend && pnpm check
	cd frontend && pnpm build

check-android:
	cd android && ./gradlew ktlintCheck lintDebug

android-apk:
	cd android && ./gradlew assembleRelease -Pandroid.injected.signing.key.alias=fals \
		-Pandroid.injected.signing.store.file=$(ANDROID_KEYSTORE_PATH) \
		-Pandroid.injected.signing.store.password=$(ANDROID_KEYSTORE_PASSWORD) \
		-Pandroid.injected.signing.key.password=$(ANDROID_KEYSTORE_PASSWORD) \
		&& cp app/build/outputs/apk/release/app-release.apk Fals.apk

check-ios:
	xcrun swift-format lint --strict -r ios/App ios/Widget ios/Shared

fix:
	uv run ruff format
	uv run ruff check --fix
	cd frontend && pnpm fix

# FASTAPI_ENV=development lets the API start before frontend/dist is built.
dev-api:
	FASTAPI_ENV=development uv run uvicorn app.api:app --reload

# Live (OpenAI) vs BSC AINA stack: latency per component, claims and evidence. Needs the API keys.
benchmark:
	FASTAPI_ENV=development uv run python backend/benchmark/bsc_vs_live.py $(ARGS)

dev-web:
	cd frontend && pnpm dev

# Unsigned Release build packaged as ios/Fals.ipa; needs Xcode 27 and xcodegen.
ios-ipa:
	cd ios && xcodegen && xcodebuild -project Fals.xcodeproj -scheme Fals -configuration Release \
		-destination generic/platform=iOS -derivedDataPath build CODE_SIGNING_ALLOWED=NO build
	cd ios && rm -rf Payload Fals.ipa && mkdir Payload && cp -R build/Build/Products/Release-iphoneos/Fals.app Payload/ \
		&& zip -qry Fals.ipa Payload

# Signs with the App Store Connect API key in ~/.appstoreconnect/private_keys and uploads to TestFlight.
BUILD_NUMBER ?= $(shell date -u +%Y%m%d%H%M)
ASC_AUTH = -allowProvisioningUpdates -authenticationKeyPath $(HOME)/.appstoreconnect/private_keys/AuthKey_$(ASC_KEY_ID).p8 \
	-authenticationKeyID $(ASC_KEY_ID) -authenticationKeyIssuerID $(ASC_ISSUER_ID)
ios-testflight:
	cd ios && xcodegen && xcodebuild archive -project Fals.xcodeproj -scheme Fals -configuration Release \
		-destination generic/platform=iOS -archivePath build/Fals.xcarchive CURRENT_PROJECT_VERSION=$(BUILD_NUMBER) $(ASC_AUTH)
	cd ios && xcodebuild -exportArchive -archivePath build/Fals.xcarchive -exportOptionsPlist ExportOptions.plist \
		-exportPath build/export $(ASC_AUTH)

APP_STORE_CONNECT_ENV = APP_STORE_CONNECT_KEY_ID=28YQTAL9Y7 \
	APP_STORE_CONNECT_ISSUER_ID=b16b00f7-c1ee-499d-8329-950c764ea87a \
	APP_STORE_CONNECT_PRIVATE_KEY_PATH=$(HOME)/.appstoreconnect/private_keys/AuthKey_28YQTAL9Y7.p8
testers:
	$(APP_STORE_CONNECT_ENV) uv run python -m app.testers

testers-remove:
	$(APP_STORE_CONNECT_ENV) uv run python -m app.testers remove

# Once, by a repo admin with gh logged in.
repo-bootstrap:
	gh repo edit --default-branch main --enable-squash-merge --squash-merge-commit-message pr-title-description --enable-merge-commit=false --enable-rebase-merge=false --delete-branch-on-merge --enable-auto-merge --allow-update-branch
	gh api -X POST 'repos/{owner}/{repo}/rulesets' --input .github/rulesets/main.json
