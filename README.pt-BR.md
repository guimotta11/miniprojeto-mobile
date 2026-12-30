[English](README.md) · **Português** · [Español](README.es.md)

# Consulta de CEP serverless na AWS

[![Validação do laboratório mobile](https://github.com/guimotta11/miniprojeto-mobile/actions/workflows/mobile-lab.yml/badge.svg?event=pull_request)](https://github.com/guimotta11/miniprojeto-mobile/actions/workflows/mobile-lab.yml)

O aplicativo Android consulta endereços brasileiros por CEP em uma API autenticada na AWS. Ele preserva os zeros à esquerda, aceita o hífen e mostra se o endereço veio do ViaCEP ou do DynamoDB.

A interface em Kotlin e Jetpack Compose usa Retrofit e autenticação pelo Cognito com AppAuth e PKCE. O API Gateway valida o token. Uma função Lambda em Python consulta o cache antes de acessar o ViaCEP. O AWS SAM define a infraestrutura e o CloudWatch registra acertos de cache, chamadas externas e latência.

## Validação

Em 28/12/2026, as 13 verificações de integração passaram na stack AWS em `us-east-2`. A API rejeitou tokens ausentes ou inválidos (401), um token de identidade (403), um CEP malformado (400) e um CEP inexistente (404). Os dois formatos do mesmo CEP usaram o mesmo registro no DynamoDB. Ao colocar `expiresAt` no passado, a Lambda voltou a consultar o ViaCEP. O TTL estava habilitado.

| Métrica do CloudWatch | Resultado |
|---|---:|
| Requisições à API / IDs encontrados nos logs | 9 / 9 |
| Invocações Lambda / IDs correlacionados | 7 / 7 |
| Respostas 4xx / 5xx da API | 5 / 0 |
| Erros da Lambda | 0 |
| Acertos / faltas no cache | 2 / 3 |
| Chamadas ao ViaCEP / falhas | 3 / 0 |
| Tempo médio da Lambda com cache / sem cache em consultas bem-sucedidas | 256,64 ms / 598,16 ms |

A comparação de latência usa duas amostras por grupo. A terceira falta no cache correspondeu ao CEP inexistente. Em um teste separado na JVM, o cliente Retrofit compilado do app consultou a API AWS e recebeu o endereço do ViaCEP e depois do cache. O APK de depuração foi compilado com a configuração da stack. Passaram sete testes do backend, dois de validação de CEP no Android e o lint do SAM.

[Evidências da integração](aws-lab/evidence/2026-12-28.json) · [PR #1](https://github.com/guimotta11/miniprojeto-mobile/pull/1)

## Teste de ponta a ponta no Android

Em 29/12/2026 (UTC), o APK assinado rodou no emulador Android 15 (API 35) pelo Android Studio. O Cognito autenticou um usuário temporário e o AppAuth retornou ao aplicativo pelo fluxo de código de autorização com PKCE. A primeira consulta de `01001000` exibiu São Paulo, SP com dados do ViaCEP. A repetição usou o DynamoDB. O CloudWatch correlacionou as duas respostas HTTP 200 com os eventos da Lambda. Após sair, o aplicativo voltou a exibir o botão de login. O usuário e o registro de teste foram removidos.

[Evidências do teste no Android](aws-lab/evidence/2026-12-29-android.json)

[Guia de implantação, configuração do Android, testes e remoção](aws-lab/README.pt-BR.md)
