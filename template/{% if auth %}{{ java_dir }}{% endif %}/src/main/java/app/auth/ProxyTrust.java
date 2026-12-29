package app.auth;

import java.util.Locale;
import org.springframework.boot.cloud.CloudPlatform;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;

/**
 * 앞단 프록시가 보낸 주소 헤더를 누구에게서 믿나(aind#78, ADR-0023). 기본값은 믿지 않는 것이다.
 *
 * <p>기록과 시도 제한은 요청의 주소({@link Sessions#ip})로 센다. 프록시 뒤에서 헤더를 읽지 않으면 모든 사람이 프록시 주소 하나로 세어져, 한 사람 때문에
 * 모두 막힐 수 있다. 헤더를 아무에게서나 읽으면 누구나 거짓 주소를 보내 제한을 피한다. 그래서 프록시 뒤에서는 Tomcat의 RemoteIpValve로, 적은 프록시가 보낸
 * 헤더만 읽는다.
 *
 * <pre>
 * server:
 *   request.header.forwarded.strategy: web-server
 *   tomcat.remoteip:
 *     internal-proxies: 10.0.0.5/32      # 믿는 프록시 주소(CIDR, 쉼표로 여럿)
 *     remote-ip-header: X-Forwarded-For
 *     protocol-header: X-Forwarded-Proto
 * </pre>
 *
 * <p>아래 설정으로는 켜지지 않는다.
 *
 * <ul>
 *   <li>{@code web-server}(옛 이름 {@code native})인데 믿는 프록시를 적지 않음: Tomcat의 기본값은 사설 주소 대역을 모두 믿는다.
 *   <li>{@code framework}: Spring의 ForwardedHeaderFilter는 보낸 이를 가리지 않고 헤더를 믿는다.
 *   <li>클라우드에서 고르지 않음: Spring Boot는 클라우드에서 값이 없으면 {@code web-server}로 둔다.
 * </ul>
 */
@Configuration
public class ProxyTrust {
  static final String STRATEGY = "server.request.header.forwarded.strategy";
  static final String OLD_STRATEGY = "server.forward-headers-strategy";
  static final String PROXIES = "server.tomcat.remoteip.internal-proxies";

  public ProxyTrust(Environment env) {
    check(env);
  }

  /** 믿으면 안 되는 설정이면 {@link IllegalStateException}. */
  static void check(Environment env) {
    String strategy = env.getProperty(STRATEGY, env.getProperty(OLD_STRATEGY));
    if (strategy == null) {
      if (CloudPlatform.getActive(env) != null) {
        throw new IllegalStateException(
            "클라우드에서는 " + STRATEGY + "를 직접 정한다: 헤더를 믿지 않으면 none, 프록시 뒤면 web-server와 " + PROXIES);
      }
      return;
    }
    switch (strategy.trim().toLowerCase(Locale.ROOT).replace('_', '-')) {
      case "none" -> {}
      case "web-server", "native" -> {
        if (!env.containsProperty(PROXIES)) {
          throw new IllegalStateException(
              "주소 헤더를 읽으려면 " + PROXIES + "에 믿는 프록시 주소를 적는다(기본값은 사설 주소 대역 전체다)");
        }
      }
      case "framework" ->
          throw new IllegalStateException(
              "framework는 누가 보낸 헤더든 믿는다. web-server와 " + PROXIES + "를 쓴다");
      default -> throw new IllegalStateException(STRATEGY + "의 값을 모른다: " + strategy);
    }
  }
}
