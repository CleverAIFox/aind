package app.auth;

import jakarta.servlet.http.HttpSession;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.oauth2.client.authentication.OAuth2AuthenticationToken;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.web.DefaultOAuth2AuthorizationRequestResolver;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizationRequestCustomizers;
import org.springframework.security.oauth2.client.web.OAuth2AuthorizationRequestResolver;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.intercept.AuthorizationFilter;
import org.springframework.security.web.authentication.AuthenticationFailureHandler;
import org.springframework.security.web.authentication.AuthenticationSuccessHandler;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.authentication.logout.HttpStatusReturningLogoutSuccessHandler;
import org.springframework.security.web.authentication.logout.LogoutHandler;
import org.springframework.security.web.context.SecurityContextHolderFilter;
import org.springframework.security.web.servlet.util.matcher.PathPatternRequestMatcher;
import org.springframework.session.web.http.CookieSerializer;
import org.springframework.session.web.http.DefaultCookieSerializer;

/**
 * 인증 스타터의 보안 설정(aind#78, ADR-0012).
 *
 * <ul>
 *   <li>로그인은 구글·카카오뿐이다. 허용 목록에 있는 계정만 들어온다({@link AllowlistUsers}).
 *   <li>브라우저에는 세션 쿠키만 간다. 세션은 Redis(Spring Session)에 있다.
 *   <li>화면 파일({@link #OPEN})을 뺀 모든 주소는 로그인해야 한다. {@code /api/}는 401, 나머지는 로그인 화면({@code /})으로 보낸다.
 *       로그인을 끄는 설정은 두지 않는다(개발 환경에도).
 *   <li>로그아웃은 세션을 지운다. 지운 쿠키로는 다시 들어오지 못한다.
 *   <li>제공자로 보내는 요청에는 {@code state}와 PKCE를 붙인다. 바뀐 {@code state}로 돌아오면 실패한다.
 *   <li>로그인하면 세션 번호를 새로 받는다(Spring Security 기본, ASVS V7.2.4).
 *   <li>계정과 접속 주소마다 실패 수를 세어 막는다({@link LoginLimits}, {@link AllowlistUsers}).
 * </ul>
 */
@Configuration
@EnableWebSecurity
public class SecurityConfig {
  /** 로그인 없이 받는 화면 파일(GET만). */
  static final String[] OPEN = {
    "/", "/index.html", "/assets/**", "/auth/**", "/favicon.ico", "/favicon.svg", "/error"
  };

  /**
   * 세션 쿠키 이름. {@code __Host-}는 Secure, Path=/, Domain 없음을 브라우저가 강제한다(ASVS V3.3.1). Safari는 {@code
   * http://localhost}에서 이 이름의 쿠키를 받지 않는다(docs/guides/auth.md).
   */
  static final String COOKIE = "__Host-SESSION";

  @Bean
  SecurityFilterChain auth(
      HttpSecurity http,
      AllowlistUsers users,
      AuthStore store,
      AuthProperties props,
      ClientRegistrationRepository registrations) {
    http.authorizeHttpRequests(
            a -> a.requestMatchers(HttpMethod.GET, OPEN).permitAll().anyRequest().authenticated())
        .exceptionHandling(e ->
            e.defaultAuthenticationEntryPointFor(
                new HttpStatusEntryPoint(HttpStatus.UNAUTHORIZED),
                PathPatternRequestMatcher.withDefaults().matcher("/api/**")))
        .oauth2Login(o ->
            o.loginPage("/")
                .authorizationEndpoint(a -> a.authorizationRequestResolver(pkce(registrations)))
                .userInfoEndpoint(u -> u.userService(users.oauth()).oidcUserService(users.oidc()))
                .successHandler(success(store))
                .failureHandler(failure(store)))
        .logout(l ->
            l.logoutUrl("/api/auth/logout")
                .addLogoutHandler(logoutRecord(store))
                .logoutSuccessHandler(
                    new HttpStatusReturningLogoutSuccessHandler(HttpStatus.NO_CONTENT))
                .invalidateHttpSession(true)
                .clearAuthentication(true)
                .deleteCookies(COOKIE))
        .csrf(c -> c.spa())
        .addFilterBefore(
            new SessionLimits(props.absoluteTimeout(), store), SecurityContextHolderFilter.class)
        .addFilterBefore(new LoginLimits(store, props.limits()), SecurityContextHolderFilter.class)
        .addFilterAfter(new TermsGate(store, props.terms().version()), AuthorizationFilter.class);
    return http.build();
  }

  /**
   * 세션 쿠키(ASVS V3.3.1 Secure, V3.3.2 SameSite, V3.3.4 HttpOnly). 설정 파일이 아니라 코드에 두어 끌 수 없게 한다. 제공자에서
   * 돌아오는 요청(다른 사이트에서 온 GET)에도 쿠키가 가야 해서 Lax다.
   */
  @Bean
  CookieSerializer sessionCookie() {
    DefaultCookieSerializer cookie = new DefaultCookieSerializer();
    cookie.setCookieName(COOKIE);
    cookie.setCookiePath("/");
    cookie.setUseHttpOnlyCookie(true);
    cookie.setUseSecureCookie(true);
    cookie.setSameSite("Lax");
    return cookie;
  }

  /** 제공자로 보내는 요청에 PKCE(code_challenge)를 붙인다. */
  static OAuth2AuthorizationRequestResolver pkce(ClientRegistrationRepository registrations) {
    DefaultOAuth2AuthorizationRequestResolver resolver =
        new DefaultOAuth2AuthorizationRequestResolver(registrations, "/oauth2/authorization");
    resolver.setAuthorizationRequestCustomizer(OAuth2AuthorizationRequestCustomizers.withPkce());
    return resolver;
  }

  /** 로그인 성공: 세션에 계정과 로그인 시각을 두고 기록한 뒤 화면으로 보낸다. */
  static AuthenticationSuccessHandler success(AuthStore store) {
    return (request, response, authentication) -> {
      OAuth2AuthenticationToken token = (OAuth2AuthenticationToken) authentication;
      String provider = token.getAuthorizedClientRegistrationId();
      String subject = token.getName();
      long account = store.account(provider, subject).orElseThrow();
      HttpSession session = request.getSession();
      session.setAttribute(Sessions.ACCOUNT, account);
      session.setAttribute(Sessions.PROVIDER, provider);
      session.setAttribute(Sessions.SUBJECT, subject);
      session.setAttribute(Sessions.STARTED, System.currentTimeMillis());
      store.event("login", provider, subject, Sessions.ip(request), Sessions.agent(request));
      response.sendRedirect("/");
    };
  }

  /** 로그인 실패: 허용 목록 거절과 그 밖의 실패를 나눠 기록하고 화면으로 보낸다. */
  static AuthenticationFailureHandler failure(AuthStore store) {
    return (request, response, exception) -> {
      if (exception instanceof Limited limited) {
        store.limitedOnce(
            limited.provider(),
            limited.subject(),
            Sessions.ip(request),
            Sessions.agent(request),
            limited.since());
        response.sendRedirect("/?error=limited");
      } else if (exception instanceof NotAllowed no) {
        store.event(
            "denied", no.provider(), no.subject(), Sessions.ip(request), Sessions.agent(request));
        response.sendRedirect("/?error=denied");
      } else {
        store.event("failed", null, null, Sessions.ip(request), Sessions.agent(request));
        response.sendRedirect("/?error=failed");
      }
    };
  }

  /** 로그아웃 기록(세션을 지우기 전에). */
  static LogoutHandler logoutRecord(AuthStore store) {
    return (request, response, authentication) -> {
      HttpSession session = request.getSession(false);
      if (session != null && session.getAttribute(Sessions.ACCOUNT) != null) {
        store.event(
            "logout",
            (String) session.getAttribute(Sessions.PROVIDER),
            (String) session.getAttribute(Sessions.SUBJECT),
            Sessions.ip(request),
            Sessions.agent(request));
      }
    };
  }
}
