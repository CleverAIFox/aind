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
      limits = new Limits(0, null, null, 0, null);
    }
    if (eventRetention == null) {
      eventRetention = Duration.ofDays(365);
    }
  }

  /**
   * 로그인 시도 제한(ASVS V6.3.1). 값이 없거나 0이면 기본값을 쓴다.
   *
   * @param accountFailures 계정이 막히기 시작하는 연속 거절 수(기본 10, Microsoft Entra 스마트 잠금의 기본값)
   * @param accountLock 처음 막는 시간(기본 1분, 같은 근거). 그 뒤 거절마다 두 배
   * @param accountLockMax 막는 시간의 끝(기본 15분, Amazon Cognito의 최대 잠금 시간). 실패 사이가 이만큼 비면 다시 센다
   * @param ipFailures 한 접속 주소가 {@code window} 안에 낼 수 있는 실패 수(기본 100)
   * @param window 접속 주소의 실패를 세는 기간(기본 1시간)
   */
  public record Limits(
      int accountFailures,
      Duration accountLock,
      Duration accountLockMax,
      int ipFailures,
      Duration window) {
    public Limits {
      accountFailures = accountFailures > 0 ? accountFailures : 10;
      accountLock = accountLock != null ? accountLock : Duration.ofMinutes(1);
      accountLockMax = accountLockMax != null ? accountLockMax : Duration.ofMinutes(15);
      ipFailures = ipFailures > 0 ? ipFailures : 100;
      window = window != null ? window : Duration.ofHours(1);
    }
  }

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
