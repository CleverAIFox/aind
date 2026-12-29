package app.auth;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * 인증 스타터의 설정(aind#78). 로그인을 끄는 값은 없다. 개발 환경에도 두지 않는다.
 *
 * @param idleTimeout 아무것도 하지 않으면 끊는 시간(사용자 결정: 30분)
 * @param absoluteTimeout 무엇을 하든 다시 로그인하는 시간(사용자 결정: 8시간)
 * @param terms 지금 약관의 판과 주소
 * @param jwt 서버끼리 쓰는 JWT
 * @param limits 로그인 시도 제한(ASVS V6.3.1)
 * @param eventRetention 로그인 기록을 두는 기간. 지나면 지운다(개인정보 보호법 제21조)
 */
@ConfigurationProperties("auth")
public record AuthProperties(
    Duration idleTimeout,
    Duration absoluteTimeout,
    Terms terms,
    Jwt jwt,
    Limits limits,
    Duration eventRetention) {

  /** 저장소가 소유한 {@code application.yaml}에 없는 값은 기본값을 쓴다. 템플릿 갱신은 그 파일을 덮지 않아, 새로 생긴 값이 없을 수 있다. */
  public AuthProperties {
    if (limits == null) {
      limits = new Limits(100, 100, Duration.ofHours(1));
    }
    if (eventRetention == null) {
      eventRetention = Duration.ofDays(365);
    }
  }

  /**
   * 로그인 시도 제한. 넘으면 {@code window} 동안 막고 {@code limited}로 기록한다.
   *
   * @param accountFailures 한 계정의 연속 거절 한도(NIST SP 800-63B-4: 100번 이하)
   * @param ipFailures 한 접속 주소의 실패 한도
   * @param window 실패를 세는 기간
   */
  public record Limits(int accountFailures, int ipFailures, Duration window) {}

  /** 지금 약관. 판이 바뀌면 다시 동의를 받는다. */
  public record Terms(String version, String url) {}

  /**
   * 서버끼리 쓰는 JWT(ES256). 브라우저와 큐 메시지에는 싣지 않는다.
   *
   * @param issuer 발급자(iss)
   * @param audience 받는 서비스(aud)
   * @param lifetime 수명. 5분을 넘을 수 없다
   * @param keyId 키 이름(kid). 키를 바꿀 때 새 이름을 쓴다
   * @param privateKey PKCS#8 DER을 base64 한 줄로(비밀값, 키체인)
   * @param publicKey X.509 DER을 base64 한 줄로(받는 서비스가 검증에 쓴다)
   */
  public record Jwt(
      String issuer,
      String audience,
      Duration lifetime,
      String keyId,
      String privateKey,
      String publicKey) {}
}
