package app.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

import jakarta.servlet.http.Cookie;
import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.web.util.UriComponentsBuilder;

/**
 * 가짜 카카오로 실제 로그인 흐름을 끝까지 돌리는 공격 시험(aind#78, ADR-0012의 ASVS 5.0.0 후보).
 *
 * <p>V7.2.4(로그인 때 새 세션), V6.3.1(계정·접속 주소 시도 제한), V8.2.2(본인 자료만), V16.3.1·V16.2.1(인증 기록과 그 내용),
 * V7.4.2(계정을 빼면 세션이 끝남, {@code AuthFlowTests}), 기록 보관 기간.
 */
@AutoConfigureMockMvc
class AuthAttackTests extends AuthTestBase {
  static final String AGENT = "AttackTest/1.0";

  @Autowired MockMvc mvc;
  @Autowired AuthStore store;
  @Autowired JdbcTemplate db;
  @Autowired EventRetention retention;

  @BeforeEach
  void clean() {
    db.update("DELETE FROM auth_event");
    db.update("DELETE FROM auth_terms_agreement");
    db.update("DELETE FROM auth_profile");
    db.update("DELETE FROM auth_account");
    db.update("DELETE FROM auth_allowlist");
  }

  /** 로그인 시작: 제공자로 보내는 주소의 state와 세션 쿠키. */
  record Started(String state, Cookie cookie) {}

  Started begin() throws Exception {
    MvcResult r = mvc.perform(get("/oauth2/authorization/kakao")).andReturn();
    String location = r.getResponse().getRedirectedUrl();
    assertThat(location).isNotNull();
    String raw =
        UriComponentsBuilder.fromUri(URI.create(location))
            .build()
            .getQueryParams()
            .getFirst("state");
    String state = URLDecoder.decode(raw, StandardCharsets.UTF_8); // 주소에 실린 값은 인코딩돼 있다
    return new Started(state, r.getResponse().getCookie(SecurityConfig.COOKIE));
  }

  /** 카카오 사용자 {@code id}로 로그인한다. 돌아온 응답. */
  MvcResult login(String id) throws Exception {
    Started s = begin();
    return mvc.perform(
            get("/login/oauth2/code/kakao")
                .param("code", "c-" + id)
                .param("state", s.state())
                .cookie(s.cookie())
                .header("User-Agent", AGENT))
        .andReturn();
  }

  List<Map<String, Object>> rows() {
    return db.queryForList("SELECT kind, provider, subject, ip, user_agent, at FROM auth_event");
  }

  @Test
  void loginIssuesNewSessionAndRecordsWhoWhenWhere() throws Exception {
    store.allow("kakao", "123");
    Started s = begin();
    MvcResult back =
        mvc.perform(
                get("/login/oauth2/code/kakao")
                    .param("code", "c-123")
                    .param("state", s.state())
                    .cookie(s.cookie())
                    .header("User-Agent", AGENT))
            .andReturn();
    assertThat(back.getResponse().getRedirectedUrl()).isEqualTo("/");
    Cookie fresh = back.getResponse().getCookie(SecurityConfig.COOKIE);
    assertThat(fresh).as("로그인하면 새 세션 쿠키를 준다").isNotNull();
    assertThat(fresh.getValue()).isNotEqualTo(s.cookie().getValue());
    int old =
        mvc.perform(get("/api/auth/me").cookie(s.cookie())).andReturn().getResponse().getStatus();
    assertThat(old).as("로그인 전 세션 번호로는 들어오지 못한다(세션 고정)").isEqualTo(401);
    int now = mvc.perform(get("/api/auth/me").cookie(fresh)).andReturn().getResponse().getStatus();
    assertThat(now).isEqualTo(200);
    Map<String, Object> row = rows().getFirst();
    assertThat(row)
        .containsEntry("kind", "login")
        .containsEntry("provider", "kakao")
        .containsEntry("subject", "123")
        .containsEntry("user_agent", AGENT);
    assertThat(row.get("ip")).isNotNull();
    assertThat(row.get("at")).isNotNull();
  }

  @Test
  void deniedLoginThroughRealFlowIsRecorded() throws Exception {
    MvcResult back = login("999");
    assertThat(back.getResponse().getRedirectedUrl()).isEqualTo("/?error=denied");
    assertThat(rows()).extracting(r -> r.get("kind")).containsExactly("denied");
    assertThat(rows().getFirst()).containsEntry("subject", "999");
  }

  /** 기록을 모두 {@code seconds}초 앞으로 민다(시간이 흐른 것처럼). */
  void elapse(int seconds) {
    db.update("UPDATE auth_event SET at = at - make_interval(secs => ?)", seconds);
  }

  long kinds(String kind) {
    return rows().stream().filter(r -> kind.equals(r.get("kind"))).count();
  }

  @Test
  void accountLockStartsAtThresholdAndDoublesPerFurtherFailure() throws Exception {
    for (int i = 0; i < 3; i++) {
      assertThat(login("777").getResponse().getRedirectedUrl()).isEqualTo("/?error=denied");
    }
    assertThat(login("777").getResponse().getRedirectedUrl())
        .as("한도에 이르면 1분 막는다")
        .isEqualTo("/?error=limited");
    elapse(61);
    assertThat(login("777").getResponse().getRedirectedUrl())
        .as("1분이 지나면 다시 시도할 수 있다")
        .isEqualTo("/?error=denied");
    elapse(61);
    assertThat(login("777").getResponse().getRedirectedUrl())
        .as("한 번 더 실패하면 2분 막는다(1분으로는 안 풀린다)")
        .isEqualTo("/?error=limited");
    elapse(60);
    assertThat(login("777").getResponse().getRedirectedUrl()).isEqualTo("/?error=denied");
  }

  @Test
  void allowingAccountLiftsLockImmediately() throws Exception {
    for (int i = 0; i < 3; i++) {
      login("778");
    }
    assertThat(login("778").getResponse().getRedirectedUrl()).isEqualTo("/?error=limited");
    store.allow("kakao", "778");
    MvcResult in = login("778");
    assertThat(in.getResponse().getRedirectedUrl()).as("허용 목록에 넣으면 바로 풀린다").isEqualTo("/");
    assertThat(in.getResponse().getCookie(SecurityConfig.COOKIE)).isNotNull();
  }

  @Test
  void accountLockIsRecordedOncePerLock() throws Exception {
    for (int i = 0; i < 3; i++) {
      login("779");
    }
    for (int i = 0; i < 4; i++) {
      assertThat(login("779").getResponse().getRedirectedUrl()).isEqualTo("/?error=limited");
    }
    assertThat(kinds("limited")).as("막힌 동안 몇 번 와도 한 줄").isEqualTo(1);
    elapse(61);
    login("779"); // 풀린 뒤 한 번 더 실패해 다시 막힌다
    login("779");
    login("779");
    assertThat(kinds("limited")).as("새로 막히면 한 줄 더").isEqualTo(2);
  }

  @Test
  void addressIsLimitedAfterRepeatedFailures() throws Exception {
    for (int i = 0; i < 8; i++) {
      login("90" + i);
    }
    MvcResult blocked = mvc.perform(get("/oauth2/authorization/kakao")).andReturn();
    assertThat(blocked.getResponse().getStatus()).isEqualTo(429);
    assertThat(blocked.getResponse().getHeader("Retry-After")).isNotNull();
    assertThat(rows()).extracting(r -> r.get("kind")).contains("limited");
  }

  @Test
  void addressBlockIsRecordedOncePerBlock() throws Exception {
    for (int i = 0; i < 8; i++) {
      login("80" + i);
    }
    for (int i = 0; i < 5; i++) {
      assertThat(status(get("/oauth2/authorization/kakao"))).isEqualTo(429);
    }
    assertThat(kinds("limited")).as("막힌 동안 몇 번 와도 한 줄").isEqualTo(1);
  }

  @Test
  void onlyOwnDataIsReachable() throws Exception {
    store.allow("kakao", "1");
    store.allow("kakao", "2");
    Cookie mine = login("1").getResponse().getCookie(SecurityConfig.COOKIE);
    login("2");
    mvc.perform(post("/api/auth/terms").cookie(mine).with(csrf()));
    long me = store.account("kakao", "1").orElseThrow();
    long other = store.account("kakao", "2").orElseThrow();
    assertThat(status(get("/api/test-owned/" + me).cookie(mine))).isEqualTo(200);
    assertThat(status(get("/api/test-owned/" + other).cookie(mine))).isEqualTo(403);
    assertThat(status(get("/api/test-owned/" + me))).isEqualTo(401);
  }

  @Test
  void historyShowsOnlyOwnEvents() throws Exception {
    store.allow("kakao", "1");
    login("555");
    Cookie mine = login("1").getResponse().getCookie(SecurityConfig.COOKIE);
    String body =
        mvc.perform(get("/api/auth/events").cookie(mine))
            .andReturn()
            .getResponse()
            .getContentAsString();
    assertThat(body).contains("\"kind\":\"login\"").doesNotContain("denied");
  }

  @Test
  void oldEventsArePurgedAfterRetention() {
    store.event("login", "kakao", "1", "127.0.0.1", AGENT);
    store.event("login", "kakao", "2", "127.0.0.1", AGENT);
    db.update(
        "UPDATE auth_event SET at = ? WHERE subject = '1'",
        java.sql.Timestamp.from(Instant.now().minus(Duration.ofDays(400))));
    assertThat(retention.purge()).isEqualTo(1);
    assertThat(rows()).extracting(r -> r.get("subject")).containsExactly("2");
  }

  @Test
  void sessionCookieUsesHostPrefix() {
    assertThat(SecurityConfig.COOKIE).startsWith("__Host-");
  }

  int status(org.springframework.test.web.servlet.RequestBuilder request) throws Exception {
    return mvc.perform(request).andReturn().getResponse().getStatus();
  }
}
