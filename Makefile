.PHONY: setup check check-backend check-frontend fix dev-api dev-web ios-ipa ios-testflight repo-bootstrap

setup:
	uv sync --all-packages
	cd frontend && pnpm install
	git config core.hooksPath .githooks

check: check-backend check-frontend

check-backend:
	uv run ruff format --check
	uv run ruff check
	uv run mypy backend/src

check-frontend:
	cd frontend && pnpm check
	cd frontend && pnpm build

fix:
	uv run ruff format
	uv run ruff check --fix
	cd frontend && pnpm fix

# FASTAPI_ENV=development lets the API start before frontend/dist is built.
dev-api:
	FASTAPI_ENV=development uv run uvicorn app.api:app --reload

dev-web:
	cd frontend && pnpm dev

# Unsigned Release build packaged as ios/Ambar.ipa; needs Xcode 27 and xcodegen.
ios-ipa:
	cd ios && xcodegen && xcodebuild -project Ambar.xcodeproj -scheme Ambar -configuration Release \
		-destination generic/platform=iOS -derivedDataPath build CODE_SIGNING_ALLOWED=NO build
	cd ios && rm -rf Payload Ambar.ipa && mkdir Payload && cp -R build/Build/Products/Release-iphoneos/Ambar.app Payload/ \
		&& zip -qry Ambar.ipa Payload

# Signs with the App Store Connect API key in ~/.appstoreconnect/private_keys and uploads to TestFlight.
BUILD_NUMBER ?= $(shell date -u +%Y%m%d%H%M)
ASC_AUTH = -allowProvisioningUpdates -authenticationKeyPath $(HOME)/.appstoreconnect/private_keys/AuthKey_$(ASC_KEY_ID).p8 \
	-authenticationKeyID $(ASC_KEY_ID) -authenticationKeyIssuerID $(ASC_ISSUER_ID)
ios-testflight:
	cd ios && xcodegen && xcodebuild archive -project Ambar.xcodeproj -scheme Ambar -configuration Release \
		-destination generic/platform=iOS -archivePath build/Ambar.xcarchive CURRENT_PROJECT_VERSION=$(BUILD_NUMBER) $(ASC_AUTH)
	cd ios && xcodebuild -exportArchive -archivePath build/Ambar.xcarchive -exportOptionsPlist ExportOptions.plist \
		-exportPath build/export $(ASC_AUTH)

# Once, by a repo admin with gh logged in.
repo-bootstrap:
	gh repo edit --default-branch main --enable-squash-merge --squash-merge-commit-message pr-title-description --enable-merge-commit=false --enable-rebase-merge=false --delete-branch-on-merge --enable-auto-merge --allow-update-branch
	gh api -X POST 'repos/{owner}/{repo}/rulesets' --input .github/rulesets/main.json
