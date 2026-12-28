[English](README.md) · **Português** · [Español](README.es.md)

# Consulta de CEP serverless na AWS

O aplicativo Android consulta endereços brasileiros por CEP em uma API autenticada na AWS. Ele preserva os zeros à esquerda, aceita o hífen e mostra se o endereço veio do ViaCEP ou do DynamoDB.

A interface em Kotlin e Jetpack Compose usa Retrofit e autenticação pelo Cognito com AppAuth e PKCE. O API Gateway valida o token. Uma função Lambda em Python consulta o cache antes de acessar o ViaCEP. O AWS SAM define a infraestrutura e o CloudWatch registra acertos de cache, chamadas externas e latência.

## Validação

O APK de depuração foi compilado. Passaram dois testes de validação e normalização de CEP no Android e sete testes em Python sobre cache, autorização, falhas do provedor e expiração. O SAM validou o template com lint. O CloudFormation reverteu a implantação após rejeitar o token da sessão. A integração na AWS e a autenticação no Android aguardam validação.

[Guia de implantação, configuração do Android, testes e remoção](aws-lab/README.pt-BR.md)
