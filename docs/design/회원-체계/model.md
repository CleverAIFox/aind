---
dialect: postgres
migrations: template/{% if auth %}{{ java_dir }}{% endif %}/src/main/resources/auth/db
tool_tables: auth_schema_history
---

# 회원 체계 데이터 모델(aind#188)

> 결정은 ADR-0024에 있다. 이 문서는 표를 만들기 전의 설계다. 0.11.0에서 인증 스타터의 모델 문서로 옮기고 표를 이 모델로 나눈다. 인증을 켠 저장소가 아직 없어 새로 만든다. 순서와 네 물음은 ADR-0021과 [데이터 모델링 안내](../../../template/docs/guides/%7B%25%20if%20data_model%20%25%7Ddata-model.md%7B%25%20endif%20%25%7D)를 따른다.

지금의 표(첫 판)와 무엇이 바뀌나:

| 지금 | 새 모델 | 까닭 |
| --- | --- | --- |
| `auth_account`(제공자, 식별자 한 쌍 = 계정 하나) | `auth_member`(회원) + `auth_login_method`(로그인 수단, 회원 하나에 여럿) | 안 바뀌는 내부 회원 번호에 이메일·구글·카카오를 붙인다 |
| `auth_profile.display_name` | `auth_profile.nickname` | 닉네임은 늘 받는다 |
| `auth_allowlist`(제공자, 식별자) | 그대로 두되 가입 방식 「끔」에서만 쓴다 | 공개·승인제에서는 허용 목록이 없다. 잠금은 `just auth unlock`으로 푼다 |
| `auth_terms_agreement`(계정, 판) | 키를 회원 번호로 | |
| 없음 | 비밀번호, 이메일 가입 신청, 재설정 링크, 이메일 변경 신청, 고르는 정보 다섯과 그 스위치 상태, 광고 수신 동의 기록, 탈퇴 회원의 통신사실확인자료 | 이번 결정 |
| `auth_event` | `member_id` 칸과 종류(연결, 끊기, 비밀번호 변경, 재설정 요청, 이메일 변경, 잠금 해제, 탈퇴)를 더한다. 탈퇴하면 그 회원의 행을 지운다 | |

## 1. 개념

관계 문장:

- 회원 하나에 로그인 수단이 하나 이상 붙는다. 로그인 수단 하나는 회원 하나에만 붙는다.
- 로그인 수단은 이메일(비밀번호), 구글, 카카오 가운데 하나다. 같은 종류의 같은 식별자는 한 회원에게만 있다.
- 이메일 로그인 수단 하나에 비밀번호 하나가 있다. 소셜 로그인 수단에는 비밀번호가 없다.
- 이메일 가입 신청 하나는 아직 회원이 아니다. 메일 링크를 연 화면에서 비밀번호, 닉네임, 약관 동의, 만 14세 확인을 내면 회원 하나와 이메일 로그인 수단 하나가 된다.
- 회원 하나에 비밀번호 재설정 링크가 여럿 있을 수 있다. 링크 하나는 회원 하나의 것이다.
- 이메일 로그인 수단 하나에 이메일 변경 신청이 여럿 있을 수 있다(대부분 쓰였거나 무효).
- 회원 하나에 프로필(닉네임) 하나가 있다.
- 회원 하나에 고르는 정보(이름, 휴대폰 번호, 주소, 생년월일, 성별)가 항목마다 0개 또는 1개 있다. 고르는 정보 항목 하나에 스위치 상태 하나가 있다.
- 회원과 약관 판은 다대다다. 동의 하나는 어느 회원이 어느 판에 언제 동의했는지다.
- 회원 하나에 광고 수신 동의 기록이 여럿 있다.
- 로그인 기록 하나는 인증 일 하나다. 회원이 없는 일(거절, 실패)도 있다.
- 통신사실확인자료 하나는 탈퇴한 회원의 접속 기록 하나를 법령에 따라 떼어 둔 것이다. 회원은 이미 없다.

```mermaid
erDiagram
  AUTH_MEMBER ||--|{ AUTH_LOGIN_METHOD : "붙는다"
  AUTH_LOGIN_METHOD ||--o| AUTH_PASSWORD : "이메일 수단만"
  AUTH_LOGIN_METHOD ||--o{ AUTH_EMAIL_CHANGE : "이메일 수단만"
  AUTH_MEMBER ||--|| AUTH_PROFILE : "닉네임"
  AUTH_MEMBER ||--o{ AUTH_RESET_TOKEN : "재설정 링크"
  AUTH_MEMBER ||--o| AUTH_MEMBER_NAME : "고르는 정보"
  AUTH_MEMBER ||--o| AUTH_MEMBER_PHONE : "고르는 정보"
  AUTH_MEMBER ||--o| AUTH_MEMBER_ADDRESS : "고르는 정보"
  AUTH_MEMBER ||--o| AUTH_MEMBER_BIRTHDATE : "고르는 정보"
  AUTH_MEMBER ||--o| AUTH_MEMBER_GENDER : "고르는 정보"
  AUTH_FIELD_STATE ||--o{ AUTH_MEMBER_NAME : "스위치"
  AUTH_MEMBER ||--o{ AUTH_TERMS_AGREEMENT : "동의"
  AUTH_TERMS ||--o{ AUTH_TERMS_AGREEMENT : "판"
  AUTH_MEMBER ||--o{ AUTH_MARKETING_CONSENT : "켜고 끈 기록"
  AUTH_MEMBER |o--o{ AUTH_EVENT : "인증 기록"
  AUTH_EMAIL_SIGNUP }o..|| AUTH_MEMBER : "화면을 내면 된다"
  AUTH_EVENT }o..o{ AUTH_COMM_RECORD : "탈퇴 때 떼어 둔다(스위치)"
```

(스위치 상태는 고르는 정보 다섯 표 모두와 같은 관계다. 그림에는 하나만 그렸다.)

### 회원 번호와 로그인 수단을 나누는 까닭

- 이메일은 바뀌고, 소셜 계정은 끊었다 다시 붙일 수 있다. 회원 번호가 로그인 수단에서 나오면 수단을 바꿀 때 회원의 모든 자료를 옮겨야 한다.
- 회원 번호는 안에서만 쓴다. 다른 표, 서버 간 JWT의 `sub`, 로그는 회원 번호를 가리킨다. 이메일이나 제공자의 식별자를 서비스 ID로 쓰지 않는다(카카오 공통 가이드, ADR-0012).
- 이메일이 같아도 두 로그인 수단을 자동으로 한 회원에 붙이지 않는다. 붙이려면 두 수단 모두로 본인임을 보인다([상태와 공격](flows.md) 3절).

## 2. 논리

| 표 | 한 행은 | 구별 | 키에 딸린 값 | 같은 값이 다른 곳에 있으면 |
| --- | --- | --- | --- | --- |
| `auth_member` | 회원 한 명 | `member_id`(안 바뀌는 내부 번호). 자연 키 없음 | 상태, 가입 시각·방법·회원 체계의 판, 만 14세 이상 확인 시각, 승인 시각 | 가입 방법은 처음 붙은 로그인 수단의 종류와 같다. 원본은 여기(수단은 끊길 수 있다) |
| `auth_login_method` | 어느 회원에게 붙은 로그인 수단 하나 | `method_id`. 자연 키 (`kind`, `subject`) | 회원, 붙인 시각, 마지막 사용 시각 | 이메일 수단의 `subject`는 정규화한 이메일이다. 연락용 이메일은 따로 두지 않고 이 값을 쓴다 |
| `auth_password` | 이메일 로그인 수단 하나의 지금 비밀번호 | `method_id` | 해시(방식 이름이 앞에 붙는다), 규칙의 판, 바꾼 시각 | 없음 |
| `auth_email_signup` | 메일 확인을 기다리는 이메일 가입 신청 하나 | `signup_id`. 같은 이메일로 여럿 있을 수 있다(먼저 낸 사람이 막지 못하게) | 정규화한 이메일, 인증 링크 해시, 만든 시각, 만료 시각. **비밀번호와 닉네임은 두지 않는다**(남이 정한 비밀번호로 계정이 열리지 않게) | 화면을 내면 회원·수단·비밀번호·프로필·동의가 되고 이 행은 지운다 |
| `auth_reset_token` | 비밀번호 재설정 링크 하나 | `token_id`. 자연 키 `token_hash` | 회원, 만료 시각, 쓴 시각, 무효로 한 시각 | 없음 |
| `auth_email_change` | 이메일 수단 하나의 이메일 변경 신청 하나 | `change_id`. 자연 키 `token_hash` | 수단, 새 이메일, 만료 시각, 쓴 시각, 무효로 한 시각 | 쓰이면 수단의 `subject`를 새 이메일로 바꾼다 |
| `auth_profile` | 회원 한 명의 닉네임 | `member_id` | 닉네임, 바꾼 시각 | 소셜 제공자의 닉네임은 처음 값으로만 쓴다. 원본은 여기 |
| `auth_member_name` | 회원 한 명의 이름 | `member_id` | 이름, 받은 시각, 받을 때 보인 고지의 판 | 없음 |
| `auth_member_phone` | 회원 한 명의 휴대폰 번호 | `member_id` | 번호(E.164), 받은 시각, 고지 판 | 없음 |
| `auth_member_address` | 회원 한 명의 주소 | `member_id` | 우편번호, 기본 주소, 상세 주소, 받은 시각, 고지 판 | 없음 |
| `auth_member_birthdate` | 회원 한 명의 생년월일 | `member_id` | 생년월일, 받은 시각, 고지 판 | 만 14세 이상 확인(`auth_member`)과 다를 수 있다. 확인은 가입 때 본인이 체크한 사실이고, 생년월일은 고르는 정보다. 서로 덮지 않는다 |
| `auth_member_gender` | 회원 한 명의 성별 | `member_id` | 성별(남, 여), 받은 시각, 고지 판. 답하지 않으면 행이 없다 | 없음 |
| `auth_field_state` | 고르는 정보 항목 하나의 스위치 상태(앱이 마지막으로 본 것) | `field` | 켜짐 여부, 끈 시각, 지울 날짜 | 원본은 설정 `auth.fields.*`다. 이 표는 설정이 바뀐 것을 알아채고 지울 날짜를 지키려고 둔다 |
| `auth_terms` | 약관 한 판 | `version` | 주소, 공개 시각 | 없음 |
| `auth_terms_agreement` | 어느 회원이 어느 약관 판에 동의한 일 | (`member_id`, `version`) | 동의 시각 | 없음 |
| `auth_marketing_consent` | 어느 회원이 어느 매체의 광고 수신 동의를 켜거나 끈 일 하나 | `consent_id` | 회원, 매체, 켬/끔, 시각, 어디서 | 지금 동의 여부는 매체마다 가장 최근 행에서 나온다(파생물) |
| `auth_allowlist` | 가입 방식 「끔」에서 들어올 수 있는 로그인 수단 하나 | (`kind`, `subject`) | 넣은 시각 | 없음 |
| `auth_event` | 탈퇴하지 않은 회원(또는 회원이 아닌 시도)의 인증 일 하나 | `event_id` | 시각, 종류, 회원(있으면), 수단 종류와 식별자, 접속 주소, 브라우저 | 없음. 1년 뒤 지운다(ADR-0023). 탈퇴하면 그 회원의 행을 바로 지운다 |
| `auth_comm_record` | 탈퇴한 회원의 접속 기록 하나 가운데 통신비밀보호법 시행령 제41조제2항제2호의 자료(접속 시각과 접속 주소) | `record_id` | 옛 회원 번호, 접속 시각, 접속 주소, 지울 날짜 | 사업용 스위치(`auth.business.comm-records`, 기본 꺼짐)를 켰을 때만 탈퇴 때 `auth_event`에서 떼어 온다. 3개월 뒤 지운다 |

### 고르는 정보를 켜고 끌 때 표는 어떻게 되나

고르는 정보 다섯은 항목마다 표 하나(회원과 1 대 0 또는 1)로 둔다. **표는 늘 만들어 두고, 켜고 끄는 것은 설정(`auth.fields.*`)이다.** 앱은 켤 때마다 설정과 `auth_field_state`를 견준다.

| 때 | 표 | 화면과 문서 |
| --- | --- | --- |
| 꺼져 있음(기본) | 표는 있으나 비어 있다 | 가입 화면과 설정 화면에 그 칸이 없다. 처리방침 양식에 그 항목이 없다 |
| 켬 | 그대로. 마이그레이션이 없다. `auth_field_state`에 켜짐 | 설정의 목적, 필수·선택, 묻는 때, 지우는 때가 화면의 고지와 처리방침 양식에 들어간다. 이미 있는 회원은 「처음 필요할 때」 묻는다 |
| 끔(켰다가) | 새로 받지 않는다. 이미 받은 값은 화면과 조회에서 숨긴다. `auth_field_state`에 끈 시각과 지울 날짜(끈 때 + 유예)를 적고, 남은 건수와 지울 날짜를 로그로 알린다 | 칸이 빠진다. 처리방침의 바뀐 판을 공개한다(제30조②) |
| 지울 날짜가 지남 | 정리 작업이 그 표의 행을 모두 지운다. 지운 건수를 로그와 기록에 남긴다(표준 개인정보 보호지침 제10조③) | |
| 지울 날짜 전에 다시 켬 | 지울 날짜를 지운다(취소). 숨긴 값이 다시 보인다 | |
| 회원이 그 정보를 지움(선택 항목) | 그 회원의 행을 바로 지운다 | |
| 탈퇴 | 그 회원의 행을 모두 지운다 | |

유예는 설정 `auth.fields-grace`로, **기본이자 최대가 5일**이다. 5일보다 크게 적으면 앱이 켜지지 않는다. 근거:

- 개인정보 보호법 제21조①: 「그 개인정보가 불필요하게 되었을 때에는 지체 없이 그 개인정보를 파기하여야 한다.」
- 표준 개인정보 보호지침(개인정보보호위원회고시 제2025-4호, 시행 2025.4.11.) 제10조①: 「… 그 개인정보가 불필요하게 되었을 때에는 정당한 사유가 없는 한 그로부터 5일 이내에 그 개인정보를 파기하여야 한다.」 5일 유예는 이 조항과 맞는다.

다른 길과 견준 것:

| 길 | 좋은 점 | 나쁜 점 |
| --- | --- | --- |
| 항목마다 표, 늘 만들어 둠(택함) | 켜고 끌 때 마이그레이션이 없다. 항목마다 받은 시각과 고지 판을 따로 남긴다. 지울 때 표 하나만 비운다 | 쓰지 않는 빈 표가 다섯 생긴다 |
| 항목마다 표, 켤 때만 마이그레이션 | 쓰지 않는 표가 없다 | 템플릿의 마이그레이션 번호가 저장소마다 달라진다 |
| 회원 표에 널 허용 칸 다섯 | 표가 적다 | 항목마다 받은 시각과 고지 판을 칸으로 늘려야 한다. 「없음」과 「받지 않음」을 가리기 어렵다 |
| 키-값 표 하나 | 항목을 더하기 쉽다 | 타입과 제약을 DB가 지키지 못한다 |

## 3. 물리

PostgreSQL. 시각은 모두 `timestamptz`, 표 이름은 `auth_`로 시작한다. 「함께 지운다」는 `ON DELETE CASCADE`다.

| 표 | 컬럼 | 타입 | 널 | 키 | 제약 |
| --- | --- | --- | --- | --- | --- |
| `auth_member` | `member_id` | `bigint` | 아님 | PK | `GENERATED ALWAYS AS IDENTITY` |
| | `status` | `text` | 아님 | | `active`, `pending_approval`, `withdrawing` |
| | `joined_at` | `timestamptz` | 아님 | | 기본 `now()` |
| | `join_method` | `text` | 아님 | | `email`, `google`, `kakao` |
| | `scheme_version` | `integer` | 아님 | | 가입할 때의 회원 체계 판 |
| | `age14_confirmed_at` | `timestamptz` | 아님 | | |
| | `approved_at` | `timestamptz` | 예 | | 승인제에서 승인한 때 |
| `auth_login_method` | `method_id` | `bigint` | 아님 | PK | |
| | `member_id` | `bigint` | 아님 | FK `auth_member` | 함께 지운다 |
| | `kind` | `text` | 아님 | | `email`, `google`, `kakao` |
| | `subject` | `text` | 아님 | | 이메일은 소문자로 바꾸고 앞뒤 공백을 뺀 값. 구글은 `sub`, 카카오는 회원번호. (`kind`, `subject`) 유일 |
| | `linked_at` | `timestamptz` | 아님 | | |
| | `last_used_at` | `timestamptz` | 예 | | |
| `auth_password` | `method_id` | `bigint` | 아님 | PK, FK `auth_login_method` | 함께 지운다. 이메일 수단만(코드가 지킨다) |
| | `hash` | `text` | 아님 | | Spring Security `DelegatingPasswordEncoder`의 `{방식}해시` |
| | `rule_version` | `integer` | 아님 | | |
| | `changed_at` | `timestamptz` | 아님 | | |
| `auth_email_signup` | `signup_id` | `bigint` | 아님 | PK | |
| | `email` | `text` | 아님 | | 정규화한 이메일. 유일하지 않다 |
| | `token_hash` | `text` | 아님 | | 링크 값의 SHA-256. 유일 |
| | `created_at`, `expires_at` | `timestamptz` | 아님 | | 만료는 만들고 24시간 |
| `auth_reset_token` | `token_id` | `bigint` | 아님 | PK | |
| | `member_id` | `bigint` | 아님 | FK `auth_member` | 함께 지운다 |
| | `token_hash` | `text` | 아님 | | 유일. 링크 값은 저장하지 않는다 |
| | `created_at`, `expires_at` | `timestamptz` | 아님 | | 만료는 만들고 30분. 새 링크를 내도 앞 링크는 만료까지 살아 있다 |
| | `used_at`, `revoked_at` | `timestamptz` | 예 | | 쓰면 `used_at`. 비밀번호가 바뀌면 남은 것 모두 `revoked_at` |
| `auth_email_change` | `change_id` | `bigint` | 아님 | PK | |
| | `method_id` | `bigint` | 아님 | FK `auth_login_method` | 함께 지운다 |
| | `new_email` | `text` | 아님 | | 정규화한 이메일 |
| | `token_hash` | `text` | 아님 | | 유일 |
| | `created_at`, `expires_at` | `timestamptz` | 아님 | | 만료는 만들고 1시간 |
| | `used_at`, `revoked_at` | `timestamptz` | 예 | | 비밀번호를 재설정하면 남은 것 모두 `revoked_at` |
| `auth_profile` | `member_id` | `bigint` | 아님 | PK, FK `auth_member` | 함께 지운다 |
| | `nickname` | `text` | 아님 | | 1~30자, 앞뒤 공백 없음 |
| | `updated_at` | `timestamptz` | 아님 | | |
| `auth_member_name` | `member_id` | `bigint` | 아님 | PK, FK `auth_member` | 함께 지운다 |
| | `name` | `text` | 아님 | | |
| | `collected_at` | `timestamptz` | 아님 | | |
| | `notice_version` | `text` | 아님 | | 받을 때 보인 고지(목적·보유 기간)의 판 |
| `auth_member_phone` | `member_id`, `collected_at`, `notice_version` | | | | 위와 같다 |
| | `phone` | `text` | 아님 | | E.164(`+8210…`) |
| `auth_member_address` | `member_id`, `collected_at`, `notice_version` | | | | 위와 같다 |
| | `postal_code`, `address`, `detail` | `text` | 아님 | | `detail`은 빈 글자열 허용 |
| `auth_member_birthdate` | `member_id`, `collected_at`, `notice_version` | | | | 위와 같다 |
| | `birthdate` | `date` | 아님 | | |
| `auth_member_gender` | `member_id`, `collected_at`, `notice_version` | | | | 위와 같다 |
| | `gender` | `text` | 아님 | | `male`, `female` 가운데 하나. 답하지 않으면 행을 만들지 않는다 |
| `auth_field_state` | `field` | `text` | 아님 | PK | `name`, `phone`, `address`, `birthdate`, `gender` |
| | `enabled` | `boolean` | 아님 | | |
| | `disabled_at`, `purge_after` | `timestamptz` | 예 | | 끄면 채우고, 다시 켜면 비운다. `purge_after <= disabled_at + 5일` |
| `auth_terms` | `version` | `text` | 아님 | PK | |
| | `url` | `text` | 아님 | | |
| | `published_at` | `timestamptz` | 아님 | | |
| `auth_terms_agreement` | `member_id` | `bigint` | 아님 | PK, FK `auth_member` | 함께 지운다 |
| | `version` | `text` | 아님 | PK, FK `auth_terms` | |
| | `agreed_at` | `timestamptz` | 아님 | | |
| `auth_marketing_consent` | `consent_id` | `bigint` | 아님 | PK | |
| | `member_id` | `bigint` | 아님 | FK `auth_member` | 함께 지운다 |
| | `channel` | `text` | 아님 | | `email`, `sms`, `push` |
| | `granted` | `boolean` | 아님 | | |
| | `at` | `timestamptz` | 아님 | | |
| | `source` | `text` | 아님 | | `signup`, `settings`, `biennial_check`, `unsubscribe_link` |
| `auth_allowlist` | `kind`, `subject` | `text` | 아님 | PK | |
| | `added_at` | `timestamptz` | 아님 | | |
| `auth_event` | `event_id` | `bigint` | 아님 | PK | |
| | `at` | `timestamptz` | 아님 | | |
| | `kind` | `text` | 아님 | | 첫 판의 종류와 `linked`, `unlinked`, `password_changed`, `reset_requested`, `email_changed`, `unlocked`, `withdrawn` |
| | `member_id` | `bigint` | 예 | | FK를 두지 않는다. 탈퇴 때 코드가 지운다(`withdrawn` 한 줄만 회원 번호로 남는다) |
| | `method_kind`, `subject`, `ip`, `user_agent` | `text` | 예 | | `unlocked`는 회원 번호와 시각만 채운다 |
| `auth_comm_record` | `record_id` | `bigint` | 아님 | PK | |
| | `former_member_id` | `bigint` | 아님 | | FK 없음(회원은 지워졌다) |
| | `at` | `timestamptz` | 아님 | | 접속 시각 |
| | `ip` | `text` | 예 | | 접속 주소 |
| | `purge_after` | `timestamptz` | 아님 | | 탈퇴 + 3개월 |

### 인덱스

| 표 | 인덱스 | 컬럼 | 왜 |
| --- | --- | --- | --- |
| `auth_login_method` | `auth_login_method_identity`(유일) | `kind`, `subject` | 로그인할 때 수단으로 회원을 찾는다. 같은 수단이 두 회원에 붙지 않게 한다 |
| `auth_login_method` | `auth_login_method_member` | `member_id` | 수단 목록, 마지막 수단 검사 |
| `auth_email_signup` | `auth_email_signup_token`(유일) | `token_hash` | 링크로 찾는다 |
| `auth_email_signup` | `auth_email_signup_expires` | `expires_at` | 만료된 신청을 지운다 |
| `auth_reset_token` | `auth_reset_token_hash`(유일) | `token_hash` | 링크로 찾는다 |
| `auth_reset_token` | `auth_reset_token_live` | `member_id`, `expires_at` | 살아 있는 링크를 센다(요청 제한), 비밀번호가 바뀌면 무효로 한다 |
| `auth_email_change` | `auth_email_change_hash`(유일) | `token_hash` | 링크로 찾는다 |
| `auth_marketing_consent` | `auth_marketing_consent_latest` | `member_id`, `channel`, `at` | 지금 동의 여부와 2년 확인 대상 |
| `auth_event` | 첫 판의 셋과 `member_id`, `at` | | 기록 화면, 탈퇴 때 지우기, 다음 로그인 화면의 보안 알림 |
| `auth_comm_record` | `auth_comm_record_purge` | `purge_after` | 3개월 지난 것을 지운다 |

## 4. 원본과 파생물

| 값 | 원본 | 파생물(원본에서 다시 만든다) |
| --- | --- | --- |
| 지금 광고 수신 동의 여부 | `auth_marketing_consent`의 매체별 가장 최근 행 | 화면의 스위치, 발송 대상 |
| 다음 2년 확인 날짜 | 가장 최근 `granted` 행의 시각 | 확인 메일 발송 목록 |
| 회원의 연락용 이메일 | 이메일 로그인 수단의 `subject` | 메일 받는 주소 |
| 이메일이 없는 소셜 회원의 보안 알림 | `auth_event`에서 마지막 로그인 뒤의 `linked`, `unlinked`, `unlocked` | 다음 로그인 화면의 알림 |
| 처리방침의 「처리하는 항목」 | 설정 `auth.fields.*` | 처리방침 양식, 가입 화면의 고지 |
| 고르는 정보를 지울 날짜 | 설정과 `auth_field_state` | 정리 작업, 로그 |
| 계정 잠금 | `auth_event`의 거절 기록과 마지막 성공·허용·`unlocked`(ADR-0023) | 막힌 때와 풀리는 때 |
