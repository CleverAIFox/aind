package app.auth;

import com.nimbusds.jose.jwk.Curve;
import com.nimbusds.jose.jwk.ECKey;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.source.ImmutableJWKSet;
import java.security.GeneralSecurityException;
import java.security.KeyFactory;
import java.security.interfaces.ECPrivateKey;
import java.security.interfaces.ECPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import org.springframework.http.client.ClientHttpRequestInterceptor;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

/**
 * 서버끼리 쓰는 JWT(ES256, aind#78). Spring Boot가 다른 서비스(FastAPI 등)를 부를 때 「이 사람이 요청했다」를 전한다.
 *
 * <p>브라우저 응답과 큐 메시지에는 싣지 않는다. 수명은 5분을 넘을 수 없다. 키 하나에 {@code kid}를 붙인다. 받는 쪽은 {@code
 * auth.jwt.public-key}로 서명, {@code iss}, {@code aud}, {@code exp}를 검증한다.
 */
@Component
public class ServiceTokens {
  static final Duration MAX = Duration.ofMinutes(5);

  private final JwtEncoder encoder;
  private final AuthProperties.Jwt cfg;

  public ServiceTokens(AuthProperties props) throws GeneralSecurityException {
    this.cfg = props.jwt();
    if (cfg.lifetime().compareTo(MAX) > 0) {
      throw new IllegalStateException("auth.jwt.lifetime은 5분을 넘을 수 없다");
    }
    KeyFactory keys = KeyFactory.getInstance("EC");
    ECPrivateKey secret =
        (ECPrivateKey) keys.generatePrivate(new PKCS8EncodedKeySpec(decode(cfg.privateKey())));
    ECPublicKey open =
        (ECPublicKey) keys.generatePublic(new X509EncodedKeySpec(decode(cfg.publicKey())));
    ECKey jwk = new ECKey.Builder(Curve.P_256, open).privateKey(secret).keyID(cfg.keyId()).build();
    this.encoder = new NimbusJwtEncoder(new ImmutableJWKSet<>(new JWKSet(jwk)));
  }

  private static byte[] decode(String base64) {
    return Base64.getDecoder().decode(base64.strip());
  }

  /** 계정 하나를 위한 JWT. */
  public String mint(long account) {
    Instant now = Instant.now();
    JwtClaimsSet claims =
        JwtClaimsSet.builder()
            .issuer(cfg.issuer())
            .audience(List.of(cfg.audience()))
            .subject(Long.toString(account))
            .issuedAt(now)
            .expiresAt(now.plus(cfg.lifetime()))
            .id(UUID.randomUUID().toString())
            .build();
    JwsHeader header = JwsHeader.with(SignatureAlgorithm.ES256).keyId(cfg.keyId()).build();
    return encoder.encode(JwtEncoderParameters.from(header, claims)).getTokenValue();
  }

  /**
   * RestClient에 붙이는 가로채기: 지금 요청의 로그인한 계정으로 JWT를 만들어 Authorization 머리에 싣는다. 로그인한 요청 밖에서 부르면 실패한다.
   */
  public ClientHttpRequestInterceptor interceptor() {
    return (request, body, execution) -> {
      ServletRequestAttributes current =
          (ServletRequestAttributes) RequestContextHolder.currentRequestAttributes();
      long account =
          Sessions.account(current.getRequest())
              .orElseThrow(() -> new IllegalStateException("로그인한 요청 안에서만 부른다"));
      request.getHeaders().setBearerAuth(mint(account));
      return execution.execute(request, body);
    };
  }
}
