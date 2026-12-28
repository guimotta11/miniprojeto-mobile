[English](README.md) · **Português** · [Español](README.es.md)

# Consulta de CEP serverless na AWS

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

A comparação de latência usa duas amostras por grupo. A terceira falta no cache correspondeu ao CEP inexistente. Em um teste separado na JVM, o cliente Retrofit compilado do app consultou a API AWS e recebeu o endereço do ViaCEP e depois do cache. O APK de depuração foi compilado com a configuração da stack. Passaram sete testes do backend, dois de validação de CEP no Android e o lint do SAM. O emulador criou a partição de dados em outro disco, mas o Windows bloqueou o acesso à virtualização por hardware e a emulação por software encerrou durante a inicialização. O Cognito retornou HTTP 200 para a solicitação de autorização com PKCE e a URI de retorno do aplicativo. Ainda falta testar o login no Android e o retorno ao aplicativo.

[Evidências da integração](aws-lab/evidence/2026-12-28.json) · [PR #1](https://github.com/guimotta11/miniprojeto-mobile/pull/1)

[Guia de implantação, configuração do Android, testes e remoção](aws-lab/README.pt-BR.md)
