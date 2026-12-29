package app.auth;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;

/** 주소 헤더를 아무에게서나 믿는 설정으로는 켜지지 않는다(aind#78, ADR-0023). */
class ProxyTrustTests {

  static MockEnvironment env(String... pairs) {
    MockEnvironment env = new MockEnvironment();
    for (int i = 0; i < pairs.length; i += 2) {
      env.setProperty(pairs[i], pairs[i + 1]);
    }
    return env;
  }

  @Test
  void noneIsAllowed() {
    assertThatCode(() -> ProxyTrust.check(env())).doesNotThrowAnyException();
    assertThatCode(() -> ProxyTrust.check(env(ProxyTrust.STRATEGY, "none")))
        .doesNotThrowAnyException();
  }

  @Test
  void webServerNeedsListedProxies() {
    assertThatThrownBy(() -> ProxyTrust.check(env(ProxyTrust.STRATEGY, "web-server")))
        .hasMessageContaining(ProxyTrust.PROXIES);
    assertThatCode(() ->
            ProxyTrust.check(
                env(ProxyTrust.STRATEGY, "web-server", ProxyTrust.PROXIES, "10.0.0.5/32")))
        .doesNotThrowAnyException();
  }

  @Test
  void deprecatedNativeNeedsListedProxiesToo() {
    assertThatThrownBy(() -> ProxyTrust.check(env("server.forward-headers-strategy", "native")))
        .hasMessageContaining(ProxyTrust.PROXIES);
  }

  @Test
  void frameworkStrategyIsRefused() {
    // Spring의 ForwardedHeaderFilter는 보낸 이를 가리지 않고 헤더를 믿는다
    assertThatThrownBy(() -> ProxyTrust.check(env(ProxyTrust.STRATEGY, "framework")))
        .hasMessageContaining("framework");
  }

  @Test
  void cloudPlatformWithoutChoiceIsRefused() {
    // 클라우드에서는 값이 없으면 web-server가 되어 사설 주소 대역을 모두 믿는다
    assertThatThrownBy(() -> ProxyTrust.check(env("spring.main.cloud-platform", "kubernetes")))
        .hasMessageContaining(ProxyTrust.STRATEGY);
  }
}
