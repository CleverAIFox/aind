package app.auth;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.spec.ECGenParameterSpec;
import java.util.Base64;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * 시험의 바탕(aind#78, 사용자 결정: 로컬은 Testcontainers, CI는 GitHub Actions의 서비스 컨테이너).
 *
 * <p>{@code AUTH_TEST_DB_URL}이 있으면(CI) 그 PostgreSQL과 {@code AUTH_TEST_REDIS_HOST}의 Redis를 쓰고, 없으면
 * 컨테이너를 띄운다. 제공자 클라이언트와 JWT 키는 시험용 값이다.
 *
 * <p>카카오는 이 기기 안의 가짜 제공자({@link #PROVIDER})로 바꾼다. 인가 코드 {@code c-<번호>}를 받으면 그 번호의 사용자를 돌려준다. 실제 로그인
 * 흐름(state, 토큰 교환, 사용자 정보, 성공·실패 처리)을 끝까지 시험한다. 시도 제한은 시험에서 계정 3번, 접속 주소 8번이다.
 */
@SpringBootTest
abstract class AuthTestBase {
  static final KeyPair KEYS = keys();
  static final boolean CI = System.getenv("AUTH_TEST_DB_URL") != null;
  static final HttpServer PROVIDER = provider();
  static PostgreSQLContainer postgres;
  static GenericContainer<?> redis;

  static KeyPair keys() {
    try {
      KeyPairGenerator g = KeyPairGenerator.getInstance("EC");
      g.initialize(new ECGenParameterSpec("secp256r1"));
      return g.generateKeyPair();
    } catch (java.security.GeneralSecurityException e) {
      throw new IllegalStateException(e);
    }
  }

  /** 가짜 카카오: 토큰은 {@code at-<코드>}, 사용자 정보는 코드의 번호. */
  static HttpServer provider() {
    try {
      HttpServer server =
          HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
      server.createContext(
          "/oauth/token",
          ex -> {
            String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            String code = body.replaceAll(".*(?:^|&)code=([^&]*).*", "$1");
            reply(
                ex,
                "{\"access_token\":\"at-"
                    + code
                    + "\",\"token_type\":\"bearer\",\"expires_in\":3600}");
          });
      server.createContext(
          "/v2/user/me",
          ex -> {
            String auth = String.valueOf(ex.getRequestHeaders().getFirst("Authorization"));
            String id = auth.replaceAll(".*at-c-", "");
            reply(ex, "{\"id\":" + id + ",\"properties\":{\"nickname\":\"여우\"}}");
          });
      server.start();
      return server;
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  static void reply(HttpExchange ex, String json) throws IOException {
    byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
    ex.getResponseHeaders().set("Content-Type", "application/json;charset=UTF-8");
    ex.sendResponseHeaders(200, bytes.length);
    try (OutputStream out = ex.getResponseBody()) {
      out.write(bytes);
    }
  }

  static synchronized void start() {
    if (postgres == null) {
      postgres = new PostgreSQLContainer("postgres:18-alpine");
      postgres.start();
      redis = new GenericContainer<>("redis:8-alpine").withExposedPorts(6379);
      redis.start();
    }
  }

  @DynamicPropertySource
  static void properties(DynamicPropertyRegistry r) {
    if (CI) {
      r.add("spring.datasource.url", () -> System.getenv("AUTH_TEST_DB_URL"));
      r.add("spring.datasource.username", () -> System.getenv("AUTH_TEST_DB_USER"));
      r.add("spring.datasource.password", () -> System.getenv("AUTH_TEST_DB_PASSWORD"));
      r.add("spring.data.redis.host", () -> System.getenv("AUTH_TEST_REDIS_HOST"));
      r.add("spring.data.redis.port", () -> System.getenv("AUTH_TEST_REDIS_PORT"));
    } else {
      start();
      r.add("spring.datasource.url", postgres::getJdbcUrl);
      r.add("spring.datasource.username", postgres::getUsername);
      r.add("spring.datasource.password", postgres::getPassword);
      r.add("spring.data.redis.host", redis::getHost);
      r.add("spring.data.redis.port", () -> redis.getMappedPort(6379));
    }
    String client = "spring.security.oauth2.client.registration.";
    for (String p : new String[] {"google", "kakao"}) {
      r.add(client + p + ".client-id", () -> "test-" + p);
      r.add(client + p + ".client-secret", () -> "test-secret");
    }
    String fake = "http://127.0.0.1:" + PROVIDER.getAddress().getPort();
    String kakao = "spring.security.oauth2.client.provider.kakao.";
    r.add(kakao + "authorization-uri", () -> fake + "/oauth/authorize");
    r.add(kakao + "token-uri", () -> fake + "/oauth/token");
    r.add(kakao + "user-info-uri", () -> fake + "/v2/user/me");
    r.add("auth.limits.account-failures", () -> "3");
    r.add("auth.limits.ip-failures", () -> "8");
    Base64.Encoder b64 = Base64.getEncoder();
    r.add("auth.jwt.private-key", () -> b64.encodeToString(KEYS.getPrivate().getEncoded()));
    r.add("auth.jwt.public-key", () -> b64.encodeToString(KEYS.getPublic().getEncoded()));
  }
}
