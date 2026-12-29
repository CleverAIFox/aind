package app.auth;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/** 인증 표를 읽고 쓴다(aind#78). 표는 auth/db의 마이그레이션이 만든다. */
@Component
public class AuthStore {
  private final JdbcTemplate db;

  public AuthStore(JdbcTemplate db) {
    this.db = db;
  }

  /** 허용 목록에 있는가. */
  public boolean allowed(String provider, String subject) {
    Integer n =
        db.queryForObject(
            "SELECT count(*) FROM auth_allowlist WHERE provider = ? AND subject = ?",
            Integer.class,
            provider,
            subject);
    return n != null && n > 0;
  }

  /** 허용 목록에 넣는다. 이미 있으면 그대로 둔다. */
  public void allow(String provider, String subject) {
    db.update(
        "INSERT INTO auth_allowlist (provider, subject) VALUES (?, ?) ON CONFLICT DO NOTHING",
        provider,
        subject);
  }

  /** 허용 목록에서 뺀다. 뺀 줄 수. */
  public int deny(String provider, String subject) {
    return db.update(
        "DELETE FROM auth_allowlist WHERE provider = ? AND subject = ?", provider, subject);
  }

  /** 허용 목록(제공자, 번호). */
  public List<String> allowlist() {
    return db.query(
        "SELECT provider, subject FROM auth_allowlist ORDER BY provider, subject",
        (rs, i) -> rs.getString(1) + " " + rs.getString(2));
  }

  /** 로그인한 계정을 만들거나 고치고, 계정 번호를 돌려준다. */
  public long login(String provider, String subject, String displayName) {
    Long id =
        db.queryForObject(
            """
            INSERT INTO auth_account (provider, subject, last_login_at) VALUES (?, ?, now())
            ON CONFLICT (provider, subject) DO UPDATE SET last_login_at = now()
            RETURNING account_id
            """,
            Long.class,
            provider,
            subject);
    long account = id == null ? -1 : id;
    db.update(
        """
        INSERT INTO auth_profile (account_id, display_name) VALUES (?, ?)
        ON CONFLICT (account_id) DO UPDATE SET display_name = EXCLUDED.display_name,
          updated_at = now()
        """,
        account,
        displayName);
    return account;
  }

  /** 계정 번호. 없으면 비어 있다. */
  public Optional<Long> account(String provider, String subject) {
    return db
        .query(
            "SELECT account_id FROM auth_account WHERE provider = ? AND subject = ?",
            (rs, i) -> rs.getLong(1),
            provider,
            subject)
        .stream()
        .findFirst();
  }

  /** 보일 이름. */
  public String displayName(long account) {
    return db
        .query(
            "SELECT display_name FROM auth_profile WHERE account_id = ?",
            (rs, i) -> rs.getString(1),
            account)
        .stream()
        .findFirst()
        .orElse("");
  }

  /** 지금 약관 판을 표에 둔다(없을 때만). */
  public void publishTerms(String version, String url) {
    db.update(
        "INSERT INTO auth_terms (version, url) VALUES (?, ?) ON CONFLICT DO NOTHING", version, url);
  }

  /** 그 판에 동의했는가. */
  public boolean agreed(long account, String version) {
    Integer n =
        db.queryForObject(
            "SELECT count(*) FROM auth_terms_agreement WHERE account_id = ? AND version = ?",
            Integer.class,
            account,
            version);
    return n != null && n > 0;
  }

  /** 동의를 남긴다(판과 시각). */
  public void agree(long account, String version) {
    db.update(
        "INSERT INTO auth_terms_agreement (account_id, version) VALUES (?, ?)"
            + " ON CONFLICT DO NOTHING",
        account,
        version);
  }

  /**
   * 한 계정의 연속 실패 수: {@code since} 뒤, 그 계정의 마지막 로그인 뒤의 거절(denied)과 제한(limited)은 세지 않는다. 제한은 세지 않아야 막힌
   * 동안 기록이 한도를 늘리지 않는다.
   */
  public int accountFailures(String provider, String subject, Instant since) {
    Integer n =
        db.queryForObject(
            "SELECT count(*) FROM auth_event WHERE provider = ? AND subject = ? AND kind = 'denied'"
                + " AND at > greatest(?, coalesce((SELECT max(at) FROM auth_event"
                + " WHERE provider = ? AND subject = ? AND kind = 'login'), '-infinity'))",
            Integer.class,
            provider,
            subject,
            Timestamp.from(since),
            provider,
            subject);
    return n == null ? 0 : n;
  }

  /** 한 접속 주소의 실패 수({@code since} 뒤의 거절과 실패). */
  public int ipFailures(String ip, Instant since) {
    Integer n =
        db.queryForObject(
            "SELECT count(*) FROM auth_event WHERE ip = ? AND kind IN ('denied', 'failed')"
                + " AND at > ?",
            Integer.class,
            ip,
            Timestamp.from(since));
    return n == null ? 0 : n;
  }

  /** 본인의 로그인 기록(최근 것부터 {@code limit}개). */
  public List<Map<String, Object>> events(String provider, String subject, int limit) {
    return db.queryForList(
        "SELECT kind, at, ip, user_agent AS agent FROM auth_event"
            + " WHERE provider = ? AND subject = ? ORDER BY at DESC, event_id DESC LIMIT ?",
        provider,
        subject,
        limit);
  }

  /** 보관 기간이 지난 기록을 지운다. 지운 줄 수. */
  public int purgeEvents(Instant before) {
    return db.update("DELETE FROM auth_event WHERE at < ?", Timestamp.from(before));
  }

  /** 로그인 기록 한 줄. */
  public void event(String kind, String provider, String subject, String ip, String agent) {
    db.update(
        "INSERT INTO auth_event (kind, provider, subject, ip, user_agent) VALUES (?, ?, ?, ?, ?)",
        kind,
        provider,
        subject,
        ip,
        agent);
  }
}
