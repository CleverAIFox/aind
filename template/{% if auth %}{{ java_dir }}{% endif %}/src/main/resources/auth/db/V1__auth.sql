-- 인증 스타터의 표(aind#78). 템플릿이 소유한다. 기록은 auth_schema_history 표에 따로 둔다.
-- 저장소의 마이그레이션과 섞이지 않게 표 이름은 모두 auth_로 시작한다.

-- 들어올 수 있는 계정. 운영자가 just auth allow로 넣는다. 공개 가입은 없다.
CREATE TABLE auth_allowlist (
  provider text NOT NULL,
  subject  text NOT NULL,
  added_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (provider, subject)
);

-- 로그인 표: (제공자, 제공자의 사용자 번호)로 계정을 가린다. 이메일로 합치지 않는다.
CREATE TABLE auth_account (
  account_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  provider      text NOT NULL,
  subject       text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_login_at timestamptz,
  CONSTRAINT auth_account_identity UNIQUE (provider, subject)
);

-- 프로필 표: 보일 이름. 로그인 표와 나눈다.
CREATE TABLE auth_profile (
  account_id   bigint PRIMARY KEY REFERENCES auth_account,
  display_name text NOT NULL,
  updated_at   timestamptz NOT NULL DEFAULT now()
);

-- 약관 판과 동의 시각
CREATE TABLE auth_terms (
  version      text PRIMARY KEY,
  url          text NOT NULL,
  published_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE auth_terms_agreement (
  account_id bigint NOT NULL REFERENCES auth_account,
  version    text NOT NULL REFERENCES auth_terms,
  agreed_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (account_id, version)
);

-- 로그인 기록: 성공, 허용 목록 거절, 실패, 로그아웃, 세션 만료, 허용 목록에서 빠짐, 시도 제한
-- 보관 기간(auth.event-retention)이 지나면 지운다(EventRetention)
CREATE TABLE auth_event (
  event_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at         timestamptz NOT NULL DEFAULT now(),
  kind       text NOT NULL CHECK (kind IN ('login', 'denied', 'failed', 'logout', 'expired', 'revoked', 'limited')),
  provider   text,
  subject    text,
  ip         text,
  user_agent text
);
CREATE INDEX auth_event_at ON auth_event (at);
CREATE INDEX auth_event_who ON auth_event (provider, subject, at);
CREATE INDEX auth_event_ip ON auth_event (ip, at);
