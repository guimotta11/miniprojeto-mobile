[English](README.md) · **Português** · [Español](README.es.md)

# Laboratório de consulta de CEP na AWS

## Arquitetura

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

O cliente Android usa o fluxo OAuth de código de autorização com PKCE no Cognito. O cliente público dispensa segredo. O API Gateway valida o emissor e o público do JWT. A Lambda exige um token de acesso e valida o CEP antes de consultar o DynamoDB.

A chave do cache é o CEP de oito dígitos em texto. A validade padrão é de 24 horas. A Lambda verifica `expiresAt` a cada leitura porque o TTL do DynamoDB remove itens vencidos de forma assíncrona. Em caso de ausência, a função faz uma chamada ao ViaCEP com timeout de cinco segundos no socket. Apenas endereços válidos entram no cache. Falhas de leitura retornam 503. Se a gravação falhar, a resposta traz o endereço consultado e `cacheExpiresAt` nulo. A API e a função mantêm os logs por sete dias. [TTL do DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html) · [ViaCEP](https://viacep.com.br/)

`GET /lab/cep/{cep}` · `Authorization: Bearer <access_token>`

| HTTP | Resultado |
|---|---|
| 200 | `source=viacep` / `source=cache` |
| 400 | Formato inválido |
| 401 / 403 | Token ausente, inválido ou de identidade |
| 404 | CEP inexistente |
| 429 / 503 | Limite de requisições ou falha temporária |

## Pré-requisitos e implantação

Use AWS CLI v2 autenticada, AWS SAM CLI e Python 3.10+ com boto3. A implantação exige permissões para os recursos do template, incluindo IAM, Cognito, API Gateway, Lambda, DynamoDB, CloudWatch e empacotamento no S3. Use uma stack dedicada com nome em minúsculas, no mesmo perfil e região. Execute os comandos em `aws-lab/`. Para um perfil nomeado, acrescente `--profile PROFILE_NAME` aos comandos da AWS, do SAM e do teste.

```sh
python -m pip install boto3
python -m unittest discover -s tests -v
sam validate --lint --region us-east-2
sam deploy --guided --stack-name mobile-cep-lab --region us-east-2 --capabilities CAPABILITY_IAM
aws cloudformation describe-stacks --stack-name mobile-cep-lab --region us-east-2 --query "Stacks[0].Outputs" --output table
```

## Testes de integração

```sh
python cloud_test.py --stack-name mobile-cep-lab --region us-east-2
```

O script cria um usuário temporário no Cognito e verifica autorização, consulta real ao ViaCEP, dois acertos de cache, CEP inválido e inexistente e renovação após simular a expiração do registro. Remove o usuário e o registro de teste. Use uma stack dedicada sem tráfego simultâneo e com o cache vazio para `01001000`. O script confere os IDs das requisições nos logs e salva `test-evidence.json` sem credenciais. O fluxo de usuário e senha é usado pelo script de teste. O aplicativo usa PKCE.

O CloudWatch publica `CacheHit`, `CacheMiss`, `UpstreamCall`, `UpstreamFailure` e `CacheFailure` no namespace `CepLookupLab`, com o nome da stack na dimensão `Lab`. Compare `CacheHitLatency` e `CacheMissLatency` em milissegundos. As medições cobrem o processamento da Lambda, com duas amostras por grupo em uma execução isolada. Os testes locais simulam indisponibilidade do provedor. Faça poucas consultas para respeitar a política de uso do ViaCEP.

## Android

Na raiz do repositório, use JDK 17, Android SDK 34 e o Gradle Wrapper. Substitua os valores de exemplo pelos outputs públicos `ApiUrl`, `AuthUrl` e `ClientId` do CloudFormation. No Windows, use `gradlew.bat` em vez de `./gradlew`. O app mantém o token de acesso em memória e pede novo login após a expiração. O retorno do Cognito usa `com.guimotta11.mobilecep://oauth2redirect`.

```sh
./gradlew :app:testDebugUnitTest :app:assembleDebug -PCEP_API_URL=API_URL -PCEP_AUTH_URL=AUTH_URL -PCEP_CLIENT_ID=CLIENT_ID
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Crie um usuário de demonstração no pool do Cognito pelo console AWS com senha temporária. Instale o APK em um emulador ou celular com navegador. Entre, conclua a troca de senha, consulte `01001-000` duas vezes e confira a origem exibida. Saia e remova o usuário de demonstração. Execute primeiro o teste automatizado, com o cache vazio.

## Remoção

Exclua a stack de teste e aguarde a conclusão no CloudFormation. Se criou um bucket S3 exclusivo para empacotar o laboratório, esvazie e remova somente esse bucket após a exclusão da stack.

```sh
sam delete --stack-name mobile-cep-lab --region us-east-2
```
