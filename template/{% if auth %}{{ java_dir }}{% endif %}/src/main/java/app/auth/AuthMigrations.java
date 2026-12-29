package app.auth;

import javax.sql.DataSource;
import org.flywaydb.core.Flyway;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.stereotype.Component;

/**
 * 인증 표의 마이그레이션(aind#78). 저장소의 마이그레이션과 기록 표를 나눈다.
 *
 * <p>위치는 {@code classpath:auth/db}, 기록 표는 {@code auth_schema_history}다. 저장소가 다른 표를 먼저 만들어 두었어도 인증
 * 표는 처음부터 만든다(기준 판 0).
 */
@Component
public class AuthMigrations implements InitializingBean {
  private final DataSource source;
  private final AuthStore store;
  private final AuthProperties props;

  public AuthMigrations(DataSource source, AuthStore store, AuthProperties props) {
    this.source = source;
    this.store = store;
    this.props = props;
  }

  /** 표를 만들고 지금 약관 판을 둔다. */
  @Override
  public void afterPropertiesSet() {
    migrate(source);
    store.publishTerms(props.terms().version(), props.terms().url());
  }

  /** 인증 표를 지금 판으로 올린다. */
  public static void migrate(DataSource source) {
    Flyway.configure()
        .dataSource(source)
        .locations("classpath:auth/db")
        .table("auth_schema_history")
        .baselineOnMigrate(true)
        .baselineVersion("0")
        .load()
        .migrate();
  }
}
