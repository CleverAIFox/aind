package app.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.Optional;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * 약관에 동의하기 전에는 API를 막는다(aind#78, 사용자 결정: 첫 판에 넣는다).
 *
 * <p>{@code /api/auth/}는 막지 않는다(상태 보기와 동의하기). 지금 판에 동의하지 않았으면 403과 {@code
 * {"error":"terms_required"}}를 돌려준다. 화면은 이것을 보고 동의 카드를 띄운다.
 */
final class TermsGate extends OncePerRequestFilter {
  private final AuthStore store;
  private final String version;

  TermsGate(AuthStore store, String version) {
    this.store = store;
    this.version = version;
  }

  @Override
  protected boolean shouldNotFilter(HttpServletRequest request) {
    String path = request.getRequestURI().substring(request.getContextPath().length());
    return !path.startsWith("/api/") || path.startsWith("/api/auth/");
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    Optional<Long> account = Sessions.account(request);
    if (account.isPresent() && !agreed(request, account.get())) {
      response.setStatus(HttpServletResponse.SC_FORBIDDEN);
      response.setContentType(MediaType.APPLICATION_JSON_VALUE);
      response.getWriter().write("{\"error\":\"terms_required\"}");
      return;
    }
    chain.doFilter(request, response);
  }

  private boolean agreed(HttpServletRequest request, long account) {
    if (version.equals(request.getSession().getAttribute(Sessions.TERMS))) {
      return true;
    }
    if (store.agreed(account, version)) {
      request.getSession().setAttribute(Sessions.TERMS, version);
      return true;
    }
    return false;
  }
}
