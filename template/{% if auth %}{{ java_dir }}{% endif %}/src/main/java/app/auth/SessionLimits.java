package app.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import java.io.IOException;
import java.time.Duration;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * 세션을 요청마다 다시 본다(aind#78).
 *
 * <ul>
 *   <li>절대 만료(사용자 결정 8시간): 로그인한 지 오래된 세션을 지운다. 기록은 {@code expired}.
 *   <li>허용 목록에서 빠진 계정: 다음 요청부터 세션을 지운다. 기록은 {@code revoked}. 허용 목록은 기본 키로 한 줄을 읽는다.
 * </ul>
 *
 * <p>아무것도 하지 않을 때의 만료(30분)는 세션 저장소(Redis)가 한다. 이 필터는 보안 문맥을 읽기 전에 돌아, 지운 세션의 요청은 로그인하지 않은 요청이 된다.
 */
final class SessionLimits extends OncePerRequestFilter {
  private final Duration absolute;
  private final AuthStore store;

  SessionLimits(Duration absolute, AuthStore store) {
    this.absolute = absolute;
    this.store = store;
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    HttpSession session = request.getSession(false);
    if (session != null && session.getAttribute(Sessions.STARTED) instanceof Long started) {
      String provider = (String) session.getAttribute(Sessions.PROVIDER);
      String subject = (String) session.getAttribute(Sessions.SUBJECT);
      String ended = null;
      if (System.currentTimeMillis() - started > absolute.toMillis()) {
        ended = "expired";
      } else if (!store.allowed(provider, subject)) {
        ended = "revoked";
      }
      if (ended != null) {
        store.event(ended, provider, subject, Sessions.ip(request), Sessions.agent(request));
        session.invalidate();
      }
    }
    chain.doFilter(request, response);
  }
}
