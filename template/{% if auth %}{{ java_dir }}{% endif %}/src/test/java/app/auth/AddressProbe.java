package app.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;
import org.springframework.web.filter.OncePerRequestFilter;

/** 시험용: 기록에 남길 주소를 돌려준다(ForwardedAddressTests). 화면 주소 목록(라우트 시험)에 들지 않게 컨트롤러가 아니라 맨 앞의 필터로 둔다. */
@Configuration
class AddressProbe {
  static final String PATH = "/test-address";

  @Bean
  FilterRegistrationBean<OncePerRequestFilter> addressProbeFilter() {
    OncePerRequestFilter probe =
        new OncePerRequestFilter() {
          @Override
          protected void doFilterInternal(
              HttpServletRequest request, HttpServletResponse response, FilterChain chain)
              throws ServletException, IOException {
            if (!PATH.equals(request.getRequestURI())) {
              chain.doFilter(request, response);
              return;
            }
            response.getWriter().write(Sessions.ip(request));
          }
        };
    FilterRegistrationBean<OncePerRequestFilter> bean = new FilterRegistrationBean<>(probe);
    bean.setOrder(Ordered.HIGHEST_PRECEDENCE);
    return bean;
  }
}
