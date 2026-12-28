[English](README.md) · [Português](README.pt-BR.md) · **Español**

# Consulta de códigos postales de Brasil en AWS

La aplicación Android consulta direcciones de Brasil por código postal (CEP) a través de una API autenticada en AWS. Conserva los ceros iniciales, acepta un guion e indica si la dirección procede de ViaCEP o DynamoDB.

La interfaz en Kotlin y Jetpack Compose usa Retrofit e inicio de sesión en Cognito con AppAuth y PKCE. API Gateway valida el token. Una función Lambda en Python consulta la caché antes de llamar a ViaCEP. AWS SAM define la infraestructura y CloudWatch registra aciertos de caché, llamadas externas y latencia.

## Validación

El 28/12/2026, las 13 comprobaciones de integración pasaron en la pila de AWS en `us-east-2`. La API rechazó tokens ausentes o inválidos (401), un token de identidad (403), un CEP con formato incorrecto (400) y un CEP inexistente (404). Los dos formatos del mismo CEP usaron el mismo registro de DynamoDB. Al establecer `expiresAt` en el pasado, Lambda volvió a consultar ViaCEP. El TTL estaba habilitado.

| Métrica de CloudWatch | Resultado |
|---|---:|
| Solicitudes a la API / identificadores en los registros | 9 / 9 |
| Invocaciones de Lambda / identificadores correlacionados | 7 / 7 |
| Respuestas 4xx / 5xx de la API | 5 / 0 |
| Errores de Lambda | 0 |
| Aciertos / fallos de caché | 2 / 3 |
| Llamadas a ViaCEP / errores | 3 / 0 |
| Tiempo medio de Lambda con caché / sin caché en consultas correctas | 256,64 ms / 598,16 ms |

La comparación usa dos muestras por grupo. El tercer fallo de caché correspondió al CEP inexistente. En una prueba independiente en la JVM, el cliente Retrofit compilado de la aplicación consultó la API de AWS y recibió la dirección de ViaCEP y luego de la caché. Se compiló el APK de depuración con la configuración de la pila. Pasaron siete pruebas del backend, dos de validación del CEP en Android y el lint de SAM. El emulador creó la partición de datos en otra unidad, pero Windows denegó el acceso a la virtualización por hardware y la emulación por software se detuvo al arrancar. Cognito devolvió HTTP 200 para la solicitud de autorización con PKCE y la URI de retorno de la aplicación. Falta probar el inicio de sesión en Android y el regreso a la aplicación.

[Evidencias de integración](aws-lab/evidence/2026-12-28.json) · [PR #1](https://github.com/guimotta11/miniprojeto-mobile/pull/1)

[Guía de implementación, configuración de Android, pruebas y eliminación](aws-lab/README.es.md)
