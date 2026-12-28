[English](README.md) · [Português](README.pt-BR.md) · **Español**

# Consulta de códigos postales de Brasil en AWS

La aplicación Android consulta direcciones de Brasil por código postal (CEP) a través de una API autenticada en AWS. Conserva los ceros iniciales, acepta un guion e indica si la dirección procede de ViaCEP o DynamoDB.

La interfaz en Kotlin y Jetpack Compose usa Retrofit e inicio de sesión en Cognito con AppAuth y PKCE. API Gateway valida el token. Una función Lambda en Python consulta la caché antes de llamar a ViaCEP. AWS SAM define la infraestructura y CloudWatch registra aciertos de caché, llamadas externas y latencia.

## Validación

Se compiló el APK de depuración. Pasaron dos pruebas de validación y normalización del CEP en Android y siete pruebas en Python sobre caché, autorización, fallos del proveedor y caducidad. SAM validó la plantilla con lint. CloudFormation revirtió la implementación al rechazar el token de sesión. La integración en AWS y el inicio de sesión en Android están pendientes de validación.

[Guía de implementación, configuración de Android, pruebas y eliminación](aws-lab/README.es.md)
