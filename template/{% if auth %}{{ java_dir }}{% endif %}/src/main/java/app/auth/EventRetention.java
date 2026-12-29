package app.auth;

import java.time.Instant;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

/**
 * 로그인 기록의 보관 기간이 지나면 지운다(aind#78). 개인정보 보호법 제21조: 보유기간이 지나면 지체 없이 파기한다.
 *
 * <p>켤 때 한 번, 그 뒤 매일 새벽 4시에 지운다. 기간은 {@code auth.event-retention}(기본 1년)이다.
 */
@Configuration
@EnableScheduling
public class EventRetention {
  private final AuthStore store;
  private final AuthProperties props;

  public EventRetention(AuthStore store, AuthProperties props) {
    this.store = store;
    this.props = props;
  }

  /** 보관 기간이 지난 기록을 지운다. 지운 줄 수. */
  @EventListener(ApplicationReadyEvent.class)
  @Scheduled(cron = "0 0 4 * * *")
  public int purge() {
    return store.purgeEvents(Instant.now().minus(props.eventRetention()));
  }
}
