package com.example.app

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.example.app.ui.theme.AppTheme
import model.Cep
import net.openid.appauth.AuthorizationException
import net.openid.appauth.AuthorizationRequest
import net.openid.appauth.AuthorizationResponse
import net.openid.appauth.AuthorizationService
import net.openid.appauth.AuthorizationServiceConfiguration
import net.openid.appauth.ResponseTypeValues
import retrofit.RetrofitInitializer
import retrofit2.Call
import retrofit2.Callback
import retrofit2.Response
import services.CepService

internal fun normalizeCep(value: String): String? =
    if (Regex("[0-9]{5}-?[0-9]{3}").matches(value)) value.replace("-", "") else null

private const val REDIRECT_URI = "com.guimotta11.mobilecep://oauth2redirect"
private const val LOGOUT_URI = "com.guimotta11.mobilecep.signout://logout"

class MainActivity : ComponentActivity() {
    private val apiUrl = BuildConfig.CEP_API_URL.trimEnd('/')
    private val authUrl = BuildConfig.CEP_AUTH_URL.trimEnd('/')
    private val clientId = BuildConfig.CEP_CLIENT_ID
    private val configured = apiUrl.startsWith("https://") &&
        authUrl.startsWith("https://") && clientId.isNotBlank()

    private lateinit var authorizationService: AuthorizationService
    private var cepService: CepService? = null
    private var activeRequest: Call<Cep>? = null
    private var accessToken: String? = null
    private var expiresAt: Long = 0
    private var signedIn by mutableStateOf(false)
    private var busy by mutableStateOf(false)
    private var input by mutableStateOf("")
    private var result by mutableStateOf<Cep?>(null)
    private var status by mutableStateOf("Entre para consultar um CEP.")

    private val authLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { activityResult ->
        val intent = activityResult.data
        val authorization = intent?.let { AuthorizationResponse.fromIntent(it) }
        val error = intent?.let { AuthorizationException.fromIntent(it) }
        if (authorization == null || error != null) {
            busy = false
            status = "Autenticação cancelada ou indisponível. Tente novamente."
        } else {
            authorizationService.performTokenRequest(authorization.createTokenExchangeRequest()) { tokens, exception ->
                runOnUiThread {
                    if (isDestroyed) return@runOnUiThread
                    busy = false
                    val token = tokens?.accessToken
                    val expiration = tokens?.accessTokenExpirationTime
                    if (exception != null || token.isNullOrBlank() || expiration == null) {
                        status = "Não foi possível autenticar. Tente novamente."
                    } else {
                        accessToken = token
                        expiresAt = expiration
                        signedIn = true
                        status = "Sessão iniciada. Informe um CEP."
                    }
                }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        authorizationService = AuthorizationService(this)
        if (configured) {
            cepService = RetrofitInitializer(apiUrl).cep
        } else {
            status = "Configure CEP_API_URL, CEP_AUTH_URL e CEP_CLIENT_ID para usar o laboratório."
        }
        setContent {
            AppTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    CepScreen()
                }
            }
        }
    }

    private fun signIn() {
        if (!configured || busy) return
        val serviceConfiguration = AuthorizationServiceConfiguration(
            Uri.parse("$authUrl/oauth2/authorize"),
            Uri.parse("$authUrl/oauth2/token")
        )
        val request = AuthorizationRequest.Builder(
            serviceConfiguration, clientId, ResponseTypeValues.CODE, Uri.parse(REDIRECT_URI)
        ).setScope("openid").build()
        busy = true
        status = "Abrindo autenticação segura…"
        try {
            authLauncher.launch(authorizationService.getAuthorizationRequestIntent(request))
        } catch (_: Exception) {
            busy = false
            status = "Nenhum navegador disponível para a autenticação."
        }
    }

    private fun clearSession(message: String) {
        activeRequest?.cancel()
        activeRequest = null
        accessToken = null
        expiresAt = 0
        signedIn = false
        busy = false
        result = null
        status = message
    }

    private fun signOut() {
        clearSession("Sessão encerrada.")
        val logoutUrl = Uri.parse("$authUrl/logout").buildUpon()
            .appendQueryParameter("client_id", clientId)
            .appendQueryParameter("logout_uri", LOGOUT_URI)
            .build()
        try {
            startActivity(Intent(Intent.ACTION_VIEW, logoutUrl))
        } catch (_: Exception) {
            status = "Sessão local encerrada. Não foi possível abrir o encerramento do Cognito."
        }
    }

    private fun search() {
        val cep = normalizeCep(input)
        if (cep == null) {
            result = null
            status = "Informe um CEP com oito dígitos."
            return
        }
        val token = accessToken
        if (token == null || System.currentTimeMillis() >= expiresAt) {
            clearSession("Sessão expirada. Entre novamente.")
            return
        }
        if (busy) return
        val service = cepService ?: return
        busy = true
        result = null
        status = "Consultando…"
        val request = service.select("Bearer $token", cep)
        activeRequest = request
        request.enqueue(object : Callback<Cep> {
            override fun onResponse(call: Call<Cep>, response: Response<Cep>) {
                if (activeRequest !== call || isDestroyed) return
                activeRequest = null
                busy = false
                if (response.isSuccessful && response.body() != null) {
                    result = response.body()
                    status = "Endereço encontrado."
                    return
                }
                when (response.code()) {
                    401, 403 -> clearSession("Sessão inválida. Entre novamente.")
                    400 -> status = "CEP inválido."
                    404 -> status = "CEP não encontrado."
                    429 -> status = "Muitas consultas. Aguarde e tente novamente."
                    503 -> status = "Consulta temporariamente indisponível. Tente mais tarde."
                    else -> status = "Não foi possível concluir a consulta."
                }
            }

            override fun onFailure(call: Call<Cep>, error: Throwable) {
                if (activeRequest !== call || isDestroyed) return
                activeRequest = null
                busy = false
                status = "Sem resposta da API. Verifique a conexão e tente novamente."
            }
        })
    }

    @Composable
    private fun CepScreen() {
        Column(
            modifier = Modifier.verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Text("Consulta de CEP", style = MaterialTheme.typography.headlineMedium)
            Text("Laboratório AWS · API Gateway, Lambda e DynamoDB", style = MaterialTheme.typography.bodyMedium)
            if (signedIn) {
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                    TextButton(onClick = ::signOut) { Text("Sair") }
                }
                OutlinedTextField(
                    value = input,
                    onValueChange = { if (it.length <= 9) input = it },
                    label = { Text("CEP") },
                    placeholder = { Text("01001-000") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    singleLine = true,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth()
                )
                Button(onClick = ::search, enabled = !busy, modifier = Modifier.fillMaxWidth()) {
                    Text("Consultar CEP")
                }
            } else {
                Button(onClick = ::signIn, enabled = configured && !busy, modifier = Modifier.fillMaxWidth()) {
                    Text("Entrar com Cognito")
                }
            }
            if (busy) CircularProgressIndicator()
            Text(status, style = MaterialTheme.typography.bodyLarge)
            result?.let { address ->
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(address.cep, style = MaterialTheme.typography.titleLarge)
                        Text(address.logradouro.orEmpty().ifBlank { "Logradouro não informado" })
                        Text(address.bairro.orEmpty())
                        Text(address.localidade + " · " + address.uf)
                        if (!address.complemento.isNullOrBlank()) Text(address.complemento)
                        Text(
                            if (address.source == "cache") "Origem: cache DynamoDB" else "Origem: ViaCEP",
                            style = MaterialTheme.typography.labelLarge
                        )
                    }
                }
            }
        }
    }

    override fun onDestroy() {
        activeRequest?.cancel()
        authorizationService.dispose()
        super.onDestroy()
    }
}
