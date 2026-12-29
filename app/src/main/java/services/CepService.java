package services;
import model.Cep;
import retrofit2.Call;
import retrofit2.http.GET;
import retrofit2.http.Header;
import retrofit2.http.Path;
public interface CepService {
    @GET("cep/{cep}")
    Call<Cep> select(@Header("Authorization") String authorization, @Path("cep") String cep);
}
