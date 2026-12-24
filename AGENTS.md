# AGENTS.md

에이전트가 이 저장소에서 지킬 규칙이다. 사람도 같은 규칙을 따른다.

## 작업 흐름

- main에 직접 쓰지 않는다. `just ship`이 브랜치를 만들어 PR을 올리고, 필수 검사를 통과하면 GitHub가 자동 병합한다.
- 커밋 메시지와 PR 제목은 [docs/guides/commit.md](docs/guides/commit.md)를 따른다.
- PR을 올리기 전에 `just check`를 통과시킨다.

## 할 일 배정

- 작업 중 발견한 일은 지금 일을 막을 때만 현재 버전(마일스톤)에 넣는다. 나머지는 이슈로 만들고, 넣을 버전과 그 이유를 적어 뒤 버전에 배정한다. 마일스톤은 `just milestone <버전>`으로 만든다.
- 두 번 밀린 이슈는 다음 릴리스에서 하거나 닫는다.

## 사실과 출처

- 확인하지 않은 사실은 쓰지 않는다. 출처가 없으면 「확인 필요」로 표시한다.
- 비밀값과 개인정보는 파일에 쓰지 않는다.

## 하지 않는 것

- 여러 파일의 본문을 일괄 치환(sed 등)하지 않는다.
- 검사를 끄거나 약화하지 않는다. 테스트 삭제, assert 약화, 훅 건너뛰기를 하지 않는다.
- 파일을 지우거나 옮기기 전에 사람에게 묻는다.

## 템플릿 변경

- `template/`이나 `copier.yml`을 바꾸면 `tests/`의 시험을 함께 고치거나 추가한다.
- 생성된 저장소의 파일을 바꾸는 변경은 PR 설명에 "갱신 시 영향"을 적는다. Renovate가 모든 저장소에 그대로 퍼뜨린다.
- 버전 태그(`just release`)는 사람이 붙인다.

## 결정 기록

- [docs/guides/adr.md](docs/guides/adr.md)의 기준에 하나라도 해당하는 결정은 `docs/adr/`에 ADR로 남긴다.
- ADR의 `status`를 `accepted`로 바꾸는 결정은 사용자만 한다. 에이전트는 `proposed`로 쓴다.
- 문서 주석은 [docs/guides/docstring.md](docs/guides/docstring.md)를 따른다.
