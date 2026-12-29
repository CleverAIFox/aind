package app.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpSession;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/** 화면이 부르는 로그인 상태와 약관 동의(aind#78). 토큰은 돌려주지 않는다. */
@RestController
@RequestMapping("/api/auth")
public class AuthController {
  private final AuthStore store;
  private final AuthProperties props;

  public AuthController(AuthStore store, AuthProperties props) {
    this.store = store;
    this.props = props;
  }

  /** 로그인한 사람의 보일 이름, 제공자, 약관 동의 여부. 로그인 전이면 401. */
  @GetMapping("/me")
  public Map<String, Object> me(HttpServletRequest request) {
    long account = account(request);
    AuthProperties.Terms terms = props.terms();
    return Map.of(
        "name", store.displayName(account),
        "provider", String.valueOf(request.getSession().getAttribute(Sessions.PROVIDER)),
        "terms",
            Map.of(
                "version", terms.version(),
                "url", terms.url(),
                "agreed", store.agreed(account, terms.version())));
  }

  /** 본인의 로그인 기록(최근 50개): 무엇을, 언제, 어디서, 어느 브라우저로(ASVS V16.2.1). */
  @GetMapping("/events")
  public List<Map<String, Object>> events(HttpServletRequest request) {
    account(request);
    HttpSession session = request.getSession();
    return store.events(
        (String) session.getAttribute(Sessions.PROVIDER),
        (String) session.getAttribute(Sessions.SUBJECT),
        50);
  }

  /** 지금 판의 약관에 동의한다(판과 시각을 남긴다). */
  @PostMapping("/terms")
  public ResponseEntity<Void> agree(HttpServletRequest request) {
    long account = account(request);
    store.agree(account, props.terms().version());
    request.getSession().setAttribute(Sessions.TERMS, props.terms().version());
    return ResponseEntity.noContent().build();
  }

  private static long account(HttpServletRequest request) {
    return Sessions.account(request)
        .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED));
  }
}
