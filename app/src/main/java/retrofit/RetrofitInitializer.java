package retrofit;

import java.util.concurrent.TimeUnit;
import okhttp3.OkHttpClient;
import retrofit2.Retrofit;
import retrofit2.converter.gson.GsonConverterFactory;
import services.CepService;

public class RetrofitInitializer {
    private final Retrofit retrofit;
    public RetrofitInitializer(String baseUrl) {
        OkHttpClient client = new OkHttpClient.Builder()
                .callTimeout(20, TimeUnit.SECONDS)
                .build();
        retrofit = new Retrofit.Builder()
                .baseUrl(baseUrl.endsWith("/") ? baseUrl : baseUrl + "/")
                .client(client)
                .addConverterFactory(GsonConverterFactory.create())
                .build();
    }
    public CepService getCep()
    {
        return retrofit.create(CepService.class);
    }
}
