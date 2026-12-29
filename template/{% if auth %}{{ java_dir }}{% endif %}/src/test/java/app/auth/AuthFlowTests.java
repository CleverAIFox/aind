package app.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.request;

import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.crypto.ECDSAVerifier;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import jakarta.servlet.http.Cookie;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.interfaces.ECPublicKey;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpMethod;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.security.core.authority.AuthorityUtils;
import org.springframework.security.core.context.SecurityContextImpl;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.oauth2.core.user.DefaultOAuth2User;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.session.Session;
import org.springframework.session.SessionRepository;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;

/**
 * 인증 스타터 첫 판의 시험(aind#78 설계안 「첫 판의 시험」).
 *
 * <p>ASVS 5.0.0 후보 가운데 V3.3.1·V3.3.2·V3.3.4(쿠키), V7.4.1(로그아웃 무효화), V10.1.2·V10.2.1(OAuth 흐름 위조)을 공격
 * 시험으로 둔다(ADR-0012).
 */
@AutoConfigureMockMvc
class AuthFlowTests extends AuthTestBase {
  static final Pattern JWT = Pattern.compile("eyJ[\\w-]+\\.[\\w-]+\\.[\\w-]*");

  @Autowired MockMvc mvc;
  @Autowired AuthStore store;
  @Autowired AllowlistUsers users;
  @Autowired ServiceTokens tokens;
  @Autowired AuthProperties props;
  @Autowired JdbcTemplate db;
  @Autowired SessionRepository<? extends Session> anySessions;
  @Autowired RequestMappingHandlerMapping mappings;

  @BeforeEach
  void clean() {
    db.update("DELETE FROM auth_event");
    db.update("DELETE FROM auth_terms_agreement");
    db.update("DELETE FROM auth_profile");
    db.update("DELETE FROM auth_account");
    db.update("DELETE FROM auth_allowlist");
  }

  @SuppressWarnings("unchecked")
  SessionRepository<Session> sessions() {
    return (SessionRepository<Session>) anySessions;
  }

  /** 허용된 카카오 사용자로 로그인한 세션을 Redis에 만들고 그 쿠키를 돌려준다. */
  Cookie loggedIn(Instant started) {
    store.allow("kakao", "123");
    DefaultOAuth2User user =
        new DefaultOAuth2User(
            AuthorityUtils.createAuthorityList("OAUTH2_USER"),
            Map.of("id", "123", "properties", Map.of("nickname", "여우")),
            "id");
    users.admit("kakao", user);
    long account = store.account("kakao", "123").orElseThrow();
    Session session = sessions().createSession();
    session.setAttribute(
        HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY,
        new SecurityContextImpl(
            new OAuth2AuthenticationToken(user, user.getAuthorities(), "kakao")));
    session.setAttribute(Sessions.ACCOUNT, account);
    session.setAttribute(Sessions.PROVIDER, "kakao");
    session.setAttribute(Sessions.SUBJECT, "123");
    session.setAttribute(Sessions.STARTED, started.toEpochMilli());
    sessions().save(session);
    String value =
        Base64.getEncoder().encodeToString(session.getId().getBytes(StandardCharsets.UTF_8));
    return new Cookie(SecurityConfig.COOKIE, value);
  }

  List<String> events() {
    return db.queryForList("SELECT kind FROM auth_event ORDER BY event_id", String.class);
  }

  @Test
  void notInAllowlistIsDeniedAndRecorded() throws Exception {
    DefaultOAuth2User user =
        new DefaultOAuth2User(
            AuthorityUtils.createAuthorityList("OAUTH2_USER"), Map.of("id", "999"), "id");
    assertThatThrownBy(() -> users.admit("kakao", user)).isInstanceOf(NotAllowed.class);
    assertThat(store.account("kakao", "999")).isEmpty();
    MockHttpServletResponse response = new MockHttpServletResponse();
    SecurityConfig.failure(store)
        .onAuthenticationFailure(
            new MockHttpServletRequest(), response, new NotAllowed("kakao", "999"));
    assertThat(response.getRedirectedUrl()).isEqualTo("/?error=denied");
    assertThat(events()).containsExactly("denied");
  }

  @Test
  void sameEmailDifferentProviderIsAnotherAccount() {
    store.allow("google", "g-1");
    store.allow("kakao", "1");
    long a = store.login("google", "g-1", "a");
    long b = store.login("kakao", "1", "a");
    assertThat(a).isNotEqualTo(b);
  }

  @Test
  void loginSuccessKeepsAccountInSessionAndRecords() throws Exception {
    store.allow("kakao", "5");
    DefaultOAuth2User user =
        new DefaultOAuth2User(
            AuthorityUtils.createAuthorityList("OAUTH2_USER"), Map.of("id", "5"), "id");
    users.admit("kakao", user);
    MockHttpServletRequest request = new MockHttpServletRequest();
    MockHttpServletResponse response = new MockHttpServletResponse();
    SecurityConfig.success(store)
        .onAuthenticationSuccess(
            request, response, new OAuth2AuthenticationToken(user, user.getAuthorities(), "kakao"));
    assertThat(request.getSession().getAttribute(Sessions.ACCOUNT)).isInstanceOf(Long.class);
    assertThat(response.getRedirectedUrl()).isEqualTo("/");
    assertThat(events()).containsExactly("login");
  }

  @Test
  void everyRouteNeedsSession() throws Exception {
    Set<String> paths = new java.util.TreeSet<>(List.of("/api/x", "/admin", "/api/auth/me"));
    for (RequestMappingInfo info : mappings.getHandlerMethods().keySet()) {
      for (String p : info.getPatternValues()) {
        paths.add(p.replaceAll("\\{[^}]+}", "1"));
      }
    }
    paths.removeAll(List.of(SecurityConfig.OPEN)); // 화면 파일과 오류 화면은 일부러 열어 둔다
    for (String path : paths) {
      for (HttpMethod method : List.of(HttpMethod.GET, HttpMethod.POST)) {
        // 화면 주소는 브라우저처럼(Accept: text/html) 부르면 로그인 화면으로, API는 401이다.
        MvcResult r =
            mvc.perform(request(method, path).accept("text/html").with(csrf())).andReturn();
        int status = r.getResponse().getStatus();
        if (path.startsWith("/api/")) {
          assertThat(status).as(method + " " + path).isEqualTo(401);
        } else {
          assertThat(status).as(method + " " + path).isEqualTo(302);
          assertThat(r.getResponse().getRedirectedUrl()).endsWith("/");
        }
        int plain =
            mvc.perform(request(method, path).with(csrf())).andReturn().getResponse().getStatus();
        assertThat(plain).as("브라우저가 아닌 " + method + " " + path).isIn(302, 401);
      }
    }
  }

  @Test
  void loginScreenOpensWithoutSession() throws Exception {
    int status = mvc.perform(get("/").accept("text/html")).andReturn().getResponse().getStatus();
    assertThat(status).isNotIn(302, 401, 403); // 화면이 아직 빌드되지 않았으면 404다
  }

  @Test
  void noJwtReachesTheBrowser() throws Exception {
    Cookie cookie = loggedIn(Instant.now());
    mvc.perform(post("/api/auth/terms").cookie(cookie).with(csrf()));
    for (MvcResult r :
        List.of(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn(),
            mvc.perform(get("/oauth2/authorization/google")).andReturn())) {
      MockHttpServletResponse res = r.getResponse();
      StringBuilder all = new StringBuilder(res.getContentAsString());
      for (String h : res.getHeaderNames()) {
        all.append(h).append(String.join(",", res.getHeaders(h)));
      }
      assertThat(JWT.matcher(all).find()).as(all.toString()).isFalse();
    }
  }

  @Test
  void noSettingTurnsLoginOff() throws IOException {
    Pattern off =
        Pattern.compile(
            "anyRequest\\(\\)\\.permitAll|security\\.enabled|auth\\.enabled|@Profile\\(|"
                + "disable-auth|noauth|web\\.ignoring");
    try (Stream<Path> files = Files.walk(Path.of("src/main"))) {
      for (Path f : files.filter(Files::isRegularFile).toList()) {
        String text = Files.readString(f);
        assertThat(off.matcher(text).find()).as(f.toString()).isFalse();
      }
    }
    assertThat(SecurityConfig.OPEN).noneMatch(p -> p.startsWith("/api"));
  }

  @Test
  void logoutKillsTheSession() throws Exception {
    Cookie cookie = loggedIn(Instant.now());
    assertThat(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(200);
    MvcResult out = mvc.perform(post("/api/auth/logout").cookie(cookie).with(csrf())).andReturn();
    assertThat(out.getResponse().getStatus()).isEqualTo(204);
    assertThat(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(401);
    assertThat(events()).containsExactly("logout");
  }

  @Test
  void oauthStartSetsSafeCookieStateAndPkce() throws Exception {
    MvcResult r = mvc.perform(get("/oauth2/authorization/google")).andReturn();
    String location = r.getResponse().getRedirectedUrl();
    assertThat(location).contains("state=").contains("code_challenge=");
    String setCookie = String.join(";", r.getResponse().getHeaders("Set-Cookie"));
    assertThat(setCookie).contains(SecurityConfig.COOKIE + "=");
    assertThat(setCookie)
        .contains("HttpOnly")
        .contains("Secure")
        .containsIgnoringCase("SameSite=Lax");
  }

  @Test
  void tamperedStateFails() throws Exception {
    MvcResult start = mvc.perform(get("/oauth2/authorization/kakao")).andReturn();
    Cookie cookie = start.getResponse().getCookie(SecurityConfig.COOKIE);
    assertThat(cookie).isNotNull();
    MvcResult back =
        mvc.perform(
                get("/login/oauth2/code/kakao")
                    .param("code", "stolen")
                    .param("state", "not-the-state")
                    .cookie(cookie))
            .andReturn();
    assertThat(back.getResponse().getRedirectedUrl()).isEqualTo("/?error=failed");
    assertThat(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(401);
    assertThat(events()).containsExactly("failed");
  }

  @Test
  void removedFromAllowlistIsBlockedOnNextRequest() throws Exception {
    Cookie cookie = loggedIn(Instant.now());
    assertThat(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(200);
    store.deny("kakao", "123");
    assertThat(
            mvc.perform(get("/api/auth/me").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(401);
    assertThat(events()).containsExactly("revoked");
  }

  @Test
  void sessionsEndAfterIdleAndAbsoluteLimits() throws Exception {
    assertThat(props.idleTimeout()).isEqualTo(Duration.ofMinutes(30));
    assertThat(sessions().createSession().getMaxInactiveInterval())
        .isEqualTo(Duration.ofMinutes(30));
    Cookie old = loggedIn(Instant.now().minus(Duration.ofHours(9)));
    assertThat(mvc.perform(get("/api/auth/me").cookie(old)).andReturn().getResponse().getStatus())
        .isEqualTo(401);
    assertThat(events()).containsExactly("expired");
  }

  @Test
  void apiWaitsForTermsAgreement() throws Exception {
    Cookie cookie = loggedIn(Instant.now());
    MvcResult blocked = mvc.perform(get("/api/things").cookie(cookie)).andReturn();
    assertThat(blocked.getResponse().getStatus()).isEqualTo(403);
    assertThat(blocked.getResponse().getContentAsString()).contains("terms_required");
    mvc.perform(post("/api/auth/terms").cookie(cookie).with(csrf()));
    assertThat(mvc.perform(get("/api/things").cookie(cookie)).andReturn().getResponse().getStatus())
        .isEqualTo(404);
    Integer agreed = db.queryForObject("SELECT count(*) FROM auth_terms_agreement", Integer.class);
    assertThat(agreed).isEqualTo(1);
  }

  @Test
  void serviceJwtIsShortLivedEs256() throws Exception {
    String token = tokens.mint(7);
    SignedJWT jwt = SignedJWT.parse(token);
    assertThat(jwt.verify(new ECDSAVerifier((ECPublicKey) KEYS.getPublic()))).isTrue();
    assertThat(jwt.getHeader().getAlgorithm()).isEqualTo(JWSAlgorithm.ES256);
    assertThat(jwt.getHeader().getKeyID()).isEqualTo(props.jwt().keyId());
    JWTClaimsSet claims = jwt.getJWTClaimsSet();
    assertThat(claims.getSubject()).isEqualTo("7");
    assertThat(claims.getAudience()).containsExactly(props.jwt().audience());
    assertThat(claims.getIssuer()).isEqualTo(props.jwt().issuer());
    assertThat(
            Duration.between(
                claims.getIssueTime().toInstant(), claims.getExpirationTime().toInstant()))
        .isLessThanOrEqualTo(ServiceTokens.MAX);
    // 받는 서비스(FastAPI 예제)가 이 토큰을 검증하는지 aind 시험이 본다(examples/auth-fastapi).
    String contract =
        String.format(
            "{\"token\":\"%s\",\"kid\":\"%s\",\"publicKey\":\"%s\","
                + "\"issuer\":\"%s\",\"audience\":\"%s\",\"sub\":\"7\"}",
            token,
            props.jwt().keyId(),
            Base64.getEncoder().encodeToString(KEYS.getPublic().getEncoded()),
            props.jwt().issuer(),
            props.jwt().audience());
    Files.writeString(Path.of("build/auth-contract.json"), contract);
  }

  @Test
  void cliAllowsListsAndDenies() {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    PrintStream print = new PrintStream(out, true, StandardCharsets.UTF_8);
    assertThat(AuthCli.run(store, new String[] {"allow", "google", "42"}, print)).isZero();
    assertThat(store.allowed("google", "42")).isTrue();
    assertThat(AuthCli.run(store, new String[] {"list"}, print)).isZero();
    assertThat(out.toString(StandardCharsets.UTF_8)).contains("google 42");
    assertThat(AuthCli.run(store, new String[] {"deny", "google", "42"}, print)).isZero();
    assertThat(store.allowed("google", "42")).isFalse();
    assertThat(AuthCli.run(store, new String[] {"allow", "naver", "1"}, print)).isEqualTo(2);
  }
}
