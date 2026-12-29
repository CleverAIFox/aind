package app.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.TestPropertySource;

/**
 * 앞단 프록시가 보낸 주소 헤더(aind#78, ADR-0023). 실제 Tomcat을 띄워 HTTP로 부른다. MockMvc는 Tomcat의 RemoteIpValve를 지나지
 * 않아 이것을 보지 못한다.
 */
class ForwardedAddressTests {

  static String seen(int port, String forwardedFor) throws Exception {
    HttpRequest.Builder request =
        HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + AddressProbe.PATH));
    if (forwardedFor != null) {
      request.header("X-Forwarded-For", forwardedFor);
    }
    return HttpClient.newHttpClient()
        .send(request.build(), HttpResponse.BodyHandlers.ofString())
        .body();
  }

  /** 기본값: 헤더를 믿지 않는다. 누가 보내든 바로 붙은 주소를 쓴다. */
  @Nested
  @SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
  class ByDefault extends AuthTestBase {
    @LocalServerPort int port;

    @Test
    void forwardedHeaderIsIgnored() throws Exception {
      assertThat(seen(port, "198.51.100.7")).isEqualTo("127.0.0.1");
    }
  }

  /** 믿는 프록시를 적으면 그 프록시가 보낸 헤더만 읽고, 오른쪽부터 처음 만나는 남의 주소를 쓴다. */
  @Nested
  @SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
  @TestPropertySource(
      properties = {
        "server.request.header.forwarded.strategy=web-server",
        "server.tomcat.remoteip.internal-proxies=127.0.0.1/32",
        "server.tomcat.remoteip.remote-ip-header=X-Forwarded-For"
      })
  class BehindTrustedProxy extends AuthTestBase {
    @LocalServerPort int port;

    @Test
    void eachClientIsCountedByItsOwnAddress() throws Exception {
      assertThat(seen(port, "198.51.100.7")).isEqualTo("198.51.100.7");
      assertThat(seen(port, "198.51.100.8")).isEqualTo("198.51.100.8");
    }

    @Test
    void addressForgedByClientIsNotUsed() throws Exception {
      // 사용자가 맨 앞에 거짓 주소를 넣어도 프록시가 붙인 맨 오른쪽 주소를 쓴다
      assertThat(seen(port, "6.6.6.6, 198.51.100.7")).isEqualTo("198.51.100.7");
    }
  }
}
