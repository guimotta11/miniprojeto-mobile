[English](README.md) · [Português](README.pt-BR.md) · **Español**

# Laboratorio de consulta de CEP en AWS

## Arquitectura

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

El cliente Android usa el flujo OAuth de código de autorización con PKCE en Cognito. El cliente público funciona sin secreto. API Gateway valida el emisor y la audiencia del JWT. Lambda exige un token de acceso y valida el CEP antes de consultar DynamoDB.

La clave de caché es la cadena de ocho dígitos. La vigencia predeterminada es de 24 horas. Lambda comprueba `expiresAt` en cada lectura porque el TTL de DynamoDB elimina los elementos caducados de forma asíncrona. Si falta el registro, se hace una llamada a ViaCEP con un tiempo de espera de cinco segundos en el socket. Solo se guardan direcciones válidas. Un fallo de lectura devuelve 503. Un fallo de escritura devuelve la dirección consultada y `cacheExpiresAt` nulo. La API y la función conservan los registros siete días. [TTL de DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html) · [ViaCEP](https://viacep.com.br/)

`GET /lab/cep/{cep}` · `Authorization: Bearer <access_token>`

| HTTP | Resultado |
|---|---|
| 200 | `source=viacep` / `source=cache` |
| 400 | Formato inválido |
| 401 / 403 | Token ausente, inválido o de identidad |
| 404 | CEP inexistente |
| 429 / 503 | Límite de solicitudes o fallo temporal |

## Requisitos e implementación

Usa AWS CLI v2 con sesión iniciada, AWS SAM CLI y Python 3.10+ con boto3. Necesitas permisos para los recursos de la plantilla, incluidos IAM, Cognito, API Gateway, Lambda, DynamoDB, CloudWatch y empaquetado en S3. Usa una pila dedicada con nombre en minúsculas y el mismo perfil y región. Ejecuta los comandos en `aws-lab/`. Para un perfil con nombre, añade `--profile PROFILE_NAME` a los comandos de AWS, SAM y pruebas.

```sh
python -m pip install boto3
python -m unittest discover -s tests -v
sam validate --lint --region us-east-2
sam deploy --guided --stack-name mobile-cep-lab --region us-east-2 --capabilities CAPABILITY_IAM
aws cloudformation describe-stacks --stack-name mobile-cep-lab --region us-east-2 --query "Stacks[0].Outputs" --output table
```

## Pruebas de integración

```sh
python cloud_test.py --stack-name mobile-cep-lab --region us-east-2
```

El script crea un usuario temporal de Cognito y comprueba la autorización, la consulta real a ViaCEP, dos aciertos de caché, un CEP inválido y otro inexistente y la renovación tras simular la caducidad. Elimina al usuario y el registro de prueba. Usa una pila dedicada sin tráfico simultáneo y con la caché vacía para `01001000`. El script verifica los identificadores de las solicitudes en los registros y guarda `test-evidence.json` sin credenciales. El script usa usuario y contraseña. Android usa PKCE.

CloudWatch publica `CacheHit`, `CacheMiss`, `UpstreamCall`, `UpstreamFailure` y `CacheFailure` en el espacio `CepLookupLab`, con el nombre de la pila como dimensión `Lab`. Compara `CacheHitLatency` y `CacheMissLatency` en milisegundos. Las mediciones cubren el procesamiento de Lambda, con dos muestras por grupo en una ejecución aislada. Las pruebas locales simulan fallos del proveedor. Limita las consultas para respetar las condiciones de uso de ViaCEP.

## Android

Desde la raíz del repositorio, usa JDK 17, Android SDK 34 y Gradle Wrapper. Sustituye los ejemplos por las salidas públicas `ApiUrl`, `AuthUrl` y `ClientId` de CloudFormation. En Windows usa `gradlew.bat` en lugar de `./gradlew`. La aplicación guarda el token de acceso en memoria y solicita iniciar sesión de nuevo al caducar. La URL de retorno de Cognito es `com.guimotta11.mobilecep://oauth2redirect`.

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug -PCEP_API_URL=API_URL -PCEP_AUTH_URL=AUTH_URL -PCEP_CLIENT_ID=CLIENT_ID
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Crea un usuario de demostración en el grupo de Cognito desde la consola AWS con una contraseña temporal. Instala el APK en un emulador o teléfono con navegador. Inicia sesión, cambia la contraseña, consulta `01001-000` dos veces y comprueba el origen mostrado. Cierra la sesión y elimina al usuario de demostración. Ejecuta primero la prueba automatizada con la caché vacía.

## Eliminación

Elimina la pila de prueba y espera a que termine CloudFormation. Si creaste un bucket S3 exclusivo para empaquetar este laboratorio, vacía y elimina únicamente ese bucket tras eliminar la pila.

```sh
sam delete --stack-name mobile-cep-lab --region us-east-2
```
