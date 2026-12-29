package app.auth;

import org.springframework.security.oauth2.core.OAuth2AuthenticationException;
import org.springframework.security.oauth2.core.OAuth2Error;

/** 한 계정의 연속 실패가 한도를 넘었다(ASVS V6.3.1). 실패 처리기가 제한으로 기록한다. */
public class Limited extends OAuth2AuthenticationException {
  private static final long serialVersionUID = 1L;

  private final String provider;
  private final String subject;

  public Limited(String provider, String subject) {
    super(new OAuth2Error("limited"), "시도가 너무 많은 계정");
    this.provider = provider;
    this.subject = subject;
  }

  public String provider() {
    return provider;
  }

  public String subject() {
    return subject;
  }
}
