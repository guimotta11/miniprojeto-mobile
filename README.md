**English** · [Português](README.pt-BR.md) · [Español](README.es.md)

# Serverless CEP lookup on AWS

This Android app looks up Brazilian postal codes (CEPs) through an authenticated AWS API. It preserves leading zeros, accepts a hyphen and displays whether the address came from ViaCEP or DynamoDB.

The Kotlin and Jetpack Compose interface uses Retrofit and Cognito sign-in with AppAuth and PKCE. API Gateway validates the token. A Python Lambda function checks the cache before contacting ViaCEP. AWS SAM defines the infrastructure, and CloudWatch records cache hits, external calls and latency.

## Validation

The debug APK compiled successfully. Two Android tests passed for input validation and normalization, and seven Python tests passed for cache behavior, authorization, provider errors and expiration. SAM lint passed. The AWS deployment rolled back after CloudFormation rejected the session token. Live integration and the Android sign-in flow await validation.

[Deployment, Android configuration, testing and cleanup](aws-lab/README.md)
