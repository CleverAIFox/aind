package app.auth;

import jakarta.servlet.http.HttpServletRequest;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

/** 시험용: 계정마다 자기 것이 있는 자료. 주소의 번호가 아니라 세션의 계정으로 본인인지 본다(ASVS V8.2.2). */
@RestController
class OwnedThings {
  @GetMapping("/api/test-owned/{owner}")
  Map<String, Object> get(@PathVariable long owner, HttpServletRequest request) {
    Sessions.requireOwner(request, owner);
    return Map.of("owner", owner);
  }
}
