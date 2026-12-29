package app.auth;

import java.io.IOException;
import java.io.PrintStream;
import java.util.Set;
import java.util.regex.Pattern;
import org.springframework.boot.env.YamlPropertySourceLoader;
import org.springframework.core.env.PropertySource;
import org.springframework.core.env.StandardEnvironment;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/**
 * 허용 목록 버튼(aind#78, 사용자 결정: DB 표에 두고 {@code just auth allow}로 넣고 뺀다).
 *
 * <p>계정 번호는 개인정보라 저장소 파일에 쓰지 않는다. 웹 서버를 띄우지 않고 application.yaml의 DB 설정만 읽는다(환경 변수는 {@code just
 * secret run}이 넘긴다).
 *
 * <pre>
 * allow &lt;제공자&gt; &lt;번호&gt;   허용 목록에 넣는다
 * deny &lt;제공자&gt; &lt;번호&gt;    허용 목록에서 뺀다
 * list                     허용 목록을 보인다
 * </pre>
 */
public final class AuthCli {
  static final Set<String> PROVIDERS = Set.of("google", "kakao");
  static final Pattern SUBJECT = Pattern.compile("[A-Za-z0-9_-]{1,255}");

  private AuthCli() {}

  public static void main(String[] args) throws IOException {
    StandardEnvironment env = new StandardEnvironment();
    for (PropertySource<?> source :
        new YamlPropertySourceLoader()
            .load("application", new ClassPathResource("application.yaml"))) {
      env.getPropertySources().addLast(source);
    }
    DriverManagerDataSource db =
        new DriverManagerDataSource(
            env.getRequiredProperty("spring.datasource.url"),
            env.getRequiredProperty("spring.datasource.username"),
            env.getRequiredProperty("spring.datasource.password"));
    AuthMigrations.migrate(db);
    System.exit(run(new AuthStore(new JdbcTemplate(db)), args, System.out));
  }

  /** 명령 하나를 처리한다. 돌려주는 값은 종료 코드다. */
  static int run(AuthStore store, String[] args, PrintStream out) {
    if (args.length == 1 && args[0].equals("list")) {
      store.allowlist().forEach(out::println);
      return 0;
    }
    if (args.length == 3 && (args[0].equals("allow") || args[0].equals("deny"))) {
      String provider = args[1];
      String subject = args[2];
      if (!PROVIDERS.contains(provider) || !SUBJECT.matcher(subject).matches()) {
        out.println("제공자는 google이나 kakao, 번호는 영문·숫자·_·- 255자까지다.");
        return 2;
      }
      if (args[0].equals("allow")) {
        store.allow(provider, subject);
        out.println("허용 목록에 넣었다: " + provider);
      } else {
        out.println(store.deny(provider, subject) > 0 ? "뺐다: " + provider : "목록에 없었다.");
      }
      return 0;
    }
    out.println("쓰는 법: allow <제공자> <번호> | deny <제공자> <번호> | list");
    return 2;
  }
}
