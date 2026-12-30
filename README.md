**English** · [Português](README.pt-BR.md) · [Español](README.es.md)

# Serverless CEP lookup on AWS

[![Mobile lab validation](https://github.com/guimotta11/miniprojeto-mobile/actions/workflows/mobile-lab.yml/badge.svg?event=pull_request)](https://github.com/guimotta11/miniprojeto-mobile/actions/workflows/mobile-lab.yml)

This Android app looks up Brazilian postal codes (CEPs) through an authenticated AWS API. It preserves leading zeros, accepts a hyphen and displays whether the address came from ViaCEP or DynamoDB.

The Kotlin and Jetpack Compose interface uses Retrofit and Cognito sign-in with AppAuth and PKCE. API Gateway validates the token. A Python Lambda function checks the cache before contacting ViaCEP. AWS SAM defines the infrastructure, and CloudWatch records cache hits, external calls and latency.

## Validation

On December 28, 2026, the AWS stack in `us-east-2` passed all 13 integration checks. The API rejected missing and invalid tokens (401), an ID token (403), a malformed CEP (400) and an unknown CEP (404). Two formats of the same CEP used the same DynamoDB record. Setting `expiresAt` in the past triggered a new ViaCEP lookup. DynamoDB TTL was enabled.

| CloudWatch metric | Result |
|---|---:|
| API requests / matched log IDs | 9 / 9 |
| Lambda invocations / matched log IDs | 7 / 7 |
| API 4xx / 5xx | 5 / 0 |
| Lambda errors | 0 |
| Cache hits / misses | 2 / 3 |
| ViaCEP calls / failures | 3 / 0 |
| Mean Lambda time for hits / successful misses | 256.64 ms / 598.16 ms |

The latency comparison uses two samples per group. The third miss was the unknown CEP. A separate JVM test ran the app's compiled Retrofit client against AWS and verified a live address followed by the cached result. The debug APK built with the deployed configuration. Seven backend tests and two Android CEP validation tests passed, along with SAM lint.

[Integration evidence](aws-lab/evidence/2026-12-28.json) · [PR #1](https://github.com/guimotta11/miniprojeto-mobile/pull/1)

## Android end-to-end test

On December 29, 2026 (UTC), the signed APK ran on the Android 15 emulator (API 35) through Android Studio. Cognito authenticated a temporary user and AppAuth returned to the app using the authorization code flow with PKCE. The first lookup of `01001000` displayed São Paulo, SP from ViaCEP. The repeat lookup used DynamoDB. CloudWatch matched both HTTP 200 responses to their Lambda events. After sign-out, the app displayed the sign-in button again. The test user and cached entry were removed.

[Android test evidence](aws-lab/evidence/2026-12-29-android.json)

[Deployment, Android configuration, testing and cleanup](aws-lab/README.md)
