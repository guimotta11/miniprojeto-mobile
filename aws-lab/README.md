**English** · [Português](README.pt-BR.md) · [Español](README.es.md)

# AWS CEP lookup lab

## Architecture

```mermaid
flowchart LR
    Android --> Cognito
    Android --> Gateway["API Gateway"]
    Gateway --> Lambda
    Lambda <--> DynamoDB
    Lambda --> ViaCEP
    Gateway --> CloudWatch
    Lambda --> CloudWatch
```

The Android client signs in through Cognito with the OAuth authorization code flow and PKCE. The public client has no secret. API Gateway validates the JWT issuer and audience. Lambda requires an access token and checks the CEP before consulting DynamoDB.

The cache uses the eight-digit string as its key. The default lifetime is 24 hours. Lambda checks `expiresAt` on every read because DynamoDB TTL deletes expired items asynchronously. A miss makes one ViaCEP request with a five-second socket timeout. Only successful addresses are cached. A read failure returns 503. A failed write returns the live address with a null `cacheExpiresAt`. The API and Lambda retain logs for seven days. [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html) · [ViaCEP](https://viacep.com.br/)

`GET /lab/cep/{cep}` · `Authorization: Bearer <access_token>`

| HTTP | Result |
|---|---|
| 200 | `source=viacep` / `source=cache` |
| 400 | Invalid format |
| 401 / 403 | Missing or invalid token, or ID token |
| 404 | Unknown CEP |
| 429 / 503 | Throttling or temporary failure |

## Prerequisites and deployment

Use AWS CLI v2 with a signed-in profile, AWS SAM CLI and Python 3.10+ with boto3. You need permission to deploy the template, including IAM, Cognito, API Gateway, Lambda, DynamoDB, CloudWatch and S3 packaging. Use a dedicated, lowercase stack name and the same profile and region throughout. Run these commands in `aws-lab/`. For a named profile, add `--profile PROFILE_NAME` to the AWS, SAM and test commands.

```sh
python -m pip install boto3
python -m unittest discover -s tests -v
sam validate --lint --region us-east-2
sam deploy --guided --stack-name mobile-cep-lab --region us-east-2 --capabilities CAPABILITY_IAM
aws cloudformation describe-stacks --stack-name mobile-cep-lab --region us-east-2 --query "Stacks[0].Outputs" --output table
```

## Integration tests

```sh
python cloud_test.py --stack-name mobile-cep-lab --region us-east-2
```

The runner creates a temporary Cognito user and checks authorization, live ViaCEP, two cache hits, input validation, a missing CEP and revalidation after setting the test item's expiration in the past. It removes its user and test entry. Use a dedicated stack with no other traffic and an empty cache for `01001000`. The runner checks request IDs in the logs and saves a sanitized `test-evidence.json`. The username/password flow is for the test runner. The Android client uses PKCE.

CloudWatch publishes `CacheHit`, `CacheMiss`, `UpstreamCall`, `UpstreamFailure` and `CacheFailure` under `CepLookupLab`, with the stack name as `Lab`. Compare `CacheHitLatency` and `CacheMissLatency` in milliseconds. The measurements cover the Lambda handler, with two samples per group in a clean run. The local unit tests simulate provider outages. Use the API sparingly to respect ViaCEP's usage policy.

## Android

From the repository root, use JDK 17, Android SDK 34 and the Gradle wrapper. Replace the placeholders with the public CloudFormation outputs `ApiUrl`, `AuthUrl` and `ClientId`. On Windows use `gradlew.bat` instead of `./gradlew`. The app keeps the access token in memory and requests a new login after expiry. The Cognito callback is `com.guimotta11.mobilecep://oauth2redirect`.

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug -PCEP_API_URL=API_URL -PCEP_AUTH_URL=AUTH_URL -PCEP_CLIENT_ID=CLIENT_ID
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Create a demo user in the Cognito pool using the AWS console and a temporary password. Install the APK on an emulator or device with a browser. Sign in, complete the password change, look up `01001-000` twice and check the displayed source. Sign out and remove the demo user. Run the automated test first, while the test cache is empty.

## Cleanup

Delete the test stack and wait for CloudFormation to finish. If you created a separate S3 packaging bucket for this lab, empty and delete only that dedicated bucket after the stack is gone.

```sh
sam delete --stack-name mobile-cep-lab --region us-east-2
```
