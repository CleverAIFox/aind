package app.auth;

import java.time.Instant;
import org.springframework.security.oauth2.core.OAuth2AuthenticationException;
import org.springframework.security.oauth2.core.OAuth2Error;

/** 한 계정의 연속 실패가 한도를 넘었다(ASVS V6.3.1). 실패 처리기가 제한으로 기록한다. */
public class Limited extends OAuth2AuthenticationException {
  private static final long serialVersionUID = 1L;

  private final String provider;
  private final String subject;
  private final Instant since;

  /**
   * @param since 이 잠금이 시작된 때(마지막 실패). 같은 잠금의 기록은 한 줄만 남긴다
   */
  public Limited(String provider, String subject, Instant since) {
    super(new OAuth2Error("limited"), "시도가 너무 많은 계정");
    this.provider = provider;
    this.subject = subject;
    this.since = since;
  }

  public Instant since() {
    return since;
  }

  public String provider() {
    return provider;
  }

  public String subject() {
    return subject;
  }
}
