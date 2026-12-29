package app.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;
import java.util.Optional;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

/** 세션에 두는 값의 이름과 읽는 법(aind#78). 세션은 Redis에 있고 브라우저에는 쿠키만 간다. */
public final class Sessions {
  /** 계정 번호(long). */
  public static final String ACCOUNT = "auth.account";

  /** 제공자(google, kakao). */
  public static final String PROVIDER = "auth.provider";

  /** 제공자의 사용자 번호. */
  public static final String SUBJECT = "auth.subject";

  /** 로그인한 때(epoch 밀리초). 절대 만료를 잰다. */
  public static final String STARTED = "auth.started";

  /** 동의한 약관 판. */
  public static final String TERMS = "auth.terms";

  private Sessions() {}

  /** 로그인한 계정 번호. 세션이 없거나 로그인 전이면 비어 있다. */
  public static Optional<Long> account(HttpServletRequest request) {
    HttpSession session = request.getSession(false);
    Object value = session == null ? null : session.getAttribute(ACCOUNT);
    return value instanceof Long id ? Optional.of(id) : Optional.empty();
  }

  /**
   * 본인의 것인지 확인한다(ASVS V8.2.2). 주소나 본문의 번호가 아니라 세션의 계정 번호와 견준다. 다르면 403, 로그인 전이면 401.
   *
   * <pre>{@code
   * Note note = notes.find(id);
   * Sessions.requireOwner(request, note.accountId());
   * }</pre>
   */
  public static void requireOwner(HttpServletRequest request, long owner) {
    long me =
        account(request).orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
    if (me != owner) {
      throw new ResponseStatusException(HttpStatus.FORBIDDEN);
    }
  }

  /** 기록에 남길 접속 주소. 앞단 프록시를 쓰면 server.forward-headers-strategy를 켠다. */
  public static String ip(HttpServletRequest request) {
    return request.getRemoteAddr();
  }

  /** 기록에 남길 브라우저 이름(200자까지). */
  public static String agent(HttpServletRequest request) {
    String agent = request.getHeader("User-Agent");
    return agent == null ? null : agent.substring(0, Math.min(agent.length(), 200));
  }
}
