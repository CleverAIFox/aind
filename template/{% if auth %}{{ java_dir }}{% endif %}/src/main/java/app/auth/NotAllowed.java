package app.auth;

import org.springframework.security.oauth2.core.OAuth2AuthenticationException;
import org.springframework.security.oauth2.core.OAuth2Error;

/** 제공자 로그인은 됐지만 허용 목록에 없는 계정. 실패 처리기가 거절로 기록한다. */
public class NotAllowed extends OAuth2AuthenticationException {
  private static final long serialVersionUID = 1L;

  private final String provider;
  private final String subject;

  public NotAllowed(String provider, String subject) {
    super(new OAuth2Error("not_allowed"), "허용 목록에 없는 계정");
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
