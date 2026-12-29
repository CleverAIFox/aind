package app.auth;

import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Optional;

/**
 * 계정의 잠금 시간(ASVS V6.3.1, ADR-0023). 연속 거절이 한도에 이르면 처음 시간만큼 막고, 그 뒤 거절마다 두 배로 늘려 끝에서 멈춘다.
 *
 * <p>실패 사이가 끝 시간만큼 비면 처음부터 다시 센다(Amazon Cognito: 잠금 뒤 15분 동안 시도가 없으면 초기화).
 */
final class AccountLock {
  private AccountLock() {}

  /** 마지막 실패에서 얼마나 막나. 한도에 못 미치면 0. */
  static Duration lockFor(int run, AuthProperties.Limits limits) {
    if (run < limits.accountFailures()) {
      return Duration.ZERO;
    }
    int doublings = Math.min(run - limits.accountFailures(), 30);
    Duration lock = limits.accountLock().multipliedBy(1L << doublings);
    return lock.compareTo(limits.accountLockMax()) > 0 ? limits.accountLockMax() : lock;
  }

  /** 지금 막혀 있으면 막힌 기간의 처음(마지막 실패)과 끝. {@code failures}는 오래된 것부터. */
  static Optional<Instant[]> lockedAt(
      List<Instant> failures, AuthProperties.Limits limits, Instant now) {
    if (failures.isEmpty()) {
      return Optional.empty();
    }
    int run = 0;
    Instant last = null;
    for (Instant t : failures) {
      boolean quiet =
          last != null && !Duration.between(last, t).minus(limits.accountLockMax()).isNegative();
      run = quiet ? 1 : run + 1;
      last = t;
    }
    Instant until = last.plus(lockFor(run, limits));
    return until.isAfter(now) ? Optional.of(new Instant[] {last, until}) : Optional.empty();
  }
}
