package app.auth;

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
 */
@SpringBootTest
abstract class AuthTestBase {
  static final KeyPair KEYS = keys();
  static final boolean CI = System.getenv("AUTH_TEST_DB_URL") != null;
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
    Base64.Encoder b64 = Base64.getEncoder();
    r.add("auth.jwt.private-key", () -> b64.encodeToString(KEYS.getPrivate().getEncoded()));
    r.add("auth.jwt.public-key", () -> b64.encodeToString(KEYS.getPublic().getEncoded()));
  }
}
