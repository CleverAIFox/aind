package app.auth;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** 계정 잠금 시간(ADR-0023): 10번에 1분, 그 뒤 거절마다 두 배, 끝 15분. */
class AccountLockTests {
  static final AuthProperties.Limits DEFAULTS = new AuthProperties.Limits(0, null, null, 0, null);

  @Test
  void defaultsFollowDecision() {
    assertThat(DEFAULTS.accountFailures()).isEqualTo(10);
    assertThat(DEFAULTS.accountLock()).isEqualTo(Duration.ofMinutes(1));
    assertThat(DEFAULTS.accountLockMax()).isEqualTo(Duration.ofMinutes(15));
    assertThat(DEFAULTS.ipFailures()).isEqualTo(100);
    assertThat(DEFAULTS.window()).isEqualTo(Duration.ofHours(1));
  }

  @Test
  void lockDoublesAndStopsAtMax() {
    assertThat(AccountLock.lockFor(9, DEFAULTS)).isZero();
    assertThat(AccountLock.lockFor(10, DEFAULTS)).isEqualTo(Duration.ofMinutes(1));
    assertThat(AccountLock.lockFor(11, DEFAULTS)).isEqualTo(Duration.ofMinutes(2));
    assertThat(AccountLock.lockFor(13, DEFAULTS)).isEqualTo(Duration.ofMinutes(8));
    assertThat(AccountLock.lockFor(14, DEFAULTS)).isEqualTo(Duration.ofMinutes(15));
    assertThat(AccountLock.lockFor(1000, DEFAULTS)).isEqualTo(Duration.ofMinutes(15));
  }

  @Test
  void quietGapStartsCountingAgain() {
    Instant start = Instant.parse("2026-12-29T00:00:00Z");
    List<Instant> failures = new ArrayList<>();
    for (int i = 0; i < 9; i++) {
      failures.add(start.plusSeconds(i));
    }
    Instant later = start.plus(Duration.ofMinutes(30)); // 15분 넘게 비었다
    failures.add(later);
    assertThat(AccountLock.lockedAt(failures, DEFAULTS, later.plusSeconds(1))).isEmpty();
    failures.add(1, start.plusMillis(500)); // 비기 전에 10번째
    assertThat(AccountLock.lockedAt(failures.subList(0, 10), DEFAULTS, start.plusSeconds(10)))
        .isPresent();
  }
}
