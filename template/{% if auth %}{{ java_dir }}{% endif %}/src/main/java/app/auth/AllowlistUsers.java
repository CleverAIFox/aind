package app.auth;

import java.time.Instant;
import java.util.Map;
import org.springframework.security.oauth2.client.oidc.userinfo.OidcUserRequest;
import org.springframework.security.oauth2.client.oidc.userinfo.OidcUserService;
import org.springframework.security.oauth2.client.userinfo.DefaultOAuth2UserService;
import org.springframework.security.oauth2.client.userinfo.OAuth2UserRequest;
import org.springframework.security.oauth2.client.userinfo.OAuth2UserService;
import org.springframework.security.oauth2.core.oidc.user.OidcUser;
import org.springframework.security.oauth2.core.user.OAuth2User;
import org.springframework.stereotype.Component;

/**
 * 제공자가 알려 준 사용자를 허용 목록과 맞춘다(aind#78).
 *
 * <p>계정은 (제공자, 제공자의 사용자 번호)로 가린다. 구글은 OIDC의 {@code sub}, 카카오는 회원번호 {@code id}다(application.yaml의
 * user-name-attribute). 이메일이 같아도 합치지 않는다. 목록에 없으면 {@link NotAllowed}로 거절하고 계정을 만들지 않는다.
 */
@Component
public class AllowlistUsers {
  private final AuthStore store;
  private final AuthProperties.Limits limits;
  private final DefaultOAuth2UserService oauth = new DefaultOAuth2UserService();
  private final OidcUserService oidc = new OidcUserService();

  public AllowlistUsers(AuthStore store, AuthProperties props) {
    this.store = store;
    this.limits = props.limits();
  }

  /** OAuth 2.0 제공자(카카오)의 사용자. */
  public OAuth2UserService<OAuth2UserRequest, OAuth2User> oauth() {
    return request ->
        admit(request.getClientRegistration().getRegistrationId(), oauth.loadUser(request));
  }

  /** OIDC 제공자(구글)의 사용자. */
  public OAuth2UserService<OidcUserRequest, OidcUser> oidc() {
    return request ->
        admit(request.getClientRegistration().getRegistrationId(), oidc.loadUser(request));
  }

  /** 허용 목록에 있으면 계정을 만들거나 고치고 그대로 돌려준다. */
  <U extends OAuth2User> U admit(String provider, U user) {
    String subject = user.getName();
    Instant since = Instant.now().minus(limits.window());
    if (store.accountFailures(provider, subject, since) >= limits.accountFailures()) {
      throw new Limited(provider, subject); // 허용 목록에 있어도 한도가 풀릴 때까지 막는다
    }
    if (!store.allowed(provider, subject)) {
      throw new NotAllowed(provider, subject);
    }
    store.login(provider, subject, displayName(user));
    return user;
  }

  /** 보일 이름: 구글은 name, 카카오는 properties.nickname. 없으면 「사용자」. */
  static String displayName(OAuth2User user) {
    Object name = user.getAttributes().get("name");
    if (name instanceof String s && !s.isBlank()) {
      return s;
    }
    if (user.getAttributes().get("properties") instanceof Map<?, ?> props
        && props.get("nickname") instanceof String s
        && !s.isBlank()) {
      return s;
    }
    return "사용자";
  }
}
