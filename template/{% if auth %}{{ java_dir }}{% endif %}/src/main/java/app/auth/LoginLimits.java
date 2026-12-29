package app.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Instant;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * 접속 주소별 로그인 시도 제한(ASVS V6.3.1). 한 주소의 실패가 한도를 넘으면 로그인 시작과 제공자에서 돌아오는 요청을 429로 막는다.
 *
 * <p>계정별 제한은 제공자가 누구인지 알려 준 뒤에 {@link AllowlistUsers}가 한다.
 */
final class LoginLimits extends OncePerRequestFilter {
  private final AuthStore store;
  private final AuthProperties.Limits limits;

  LoginLimits(AuthStore store, AuthProperties.Limits limits) {
    this.store = store;
    this.limits = limits;
  }

  @Override
  protected boolean shouldNotFilter(HttpServletRequest request) {
    String path = request.getRequestURI();
    return !path.startsWith("/oauth2/authorization/") && !path.startsWith("/login/oauth2/code/");
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    String ip = Sessions.ip(request);
    Instant since = Instant.now().minus(limits.window());
    if (store.ipFailures(ip, since) >= limits.ipFailures()) {
      store.event("limited", null, null, ip, Sessions.agent(request));
      response.setHeader("Retry-After", String.valueOf(limits.window().toSeconds()));
      response.sendError(429);
      return;
    }
    chain.doFilter(request, response);
  }
}
