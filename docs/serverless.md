# 서버리스 점검 설계와 호출 규약

현재 CLI는 로컬에서 실행한다. [개발 API 배포와 권한 검증](dev-deployment.md)을 완료했다. 아래 오른쪽의 운영 환경은 배포 전 설계다.

```mermaid
flowchart LR
  subgraph local["현재 · 로컬"]
    user["운영자"] --> cli["CLI · scan / compare"]
    cli -->|프로필로 조회| aws["STS · EC2"]
    cli <-->|읽기와 쓰기| disk["로컬 JSON"]
  end
  subgraph target["목표 · 운영 환경"]
    operator["운영자 브라우저"] <-->|로그인| pool["Cognito"]
    operator -->|액세스 토큰| auth["API Gateway HTTP API · JWT 확인"]
    auth -->|허용된 요청만 전달| api["API 어댑터"]
    api -->|실행 ID 전달| fn["Lambda · scan"]
    fn -->|실행 역할로 조회| cloud["STS · EC2"]
    fn -->|결과 저장| db["전용 DynamoDB 테이블"]
    api -->|이력 조회와 비교| db
    demo["공개 데모"] --> fake["가상 JSON"]
  end
```

공개 데모는 운영 API에 연결하지 않는다. 운영자는 인증 후 새 점검을 시작한다. 어댑터가 입력을 검사하고 허용된 호출만 전달한다. 점검 함수는 배포 설정에서 범위를 읽고 실제 계정 번호는 STS 응답에서 얻는다. Project 필터는 조회 결과를 좁히는 용도다. 실행 역할의 권한과 호출자 인증은 별도로 검증한다.

## 현재 구현한 내부 호출

- 진입점은 `aws_lab_audit.handler.lambda_handler`다. Terraform처럼 `AUDIT_TABLE`을 설정하면 내부 입력은 `{"run":"<실행 ID>"}`다. 호출자는 [new_run()으로 발급한 ID](history.md#저장과-조회-검증)를 재시도마다 재사용한다. 테이블 환경 변수가 없을 때만 `{}`로 저장 없이 점검한다. HTTP 이벤트를 그대로 전달하면 거부한다.
- 예시 설정은 `AUDIT_REGION=ap-southeast-2`, `AUDIT_PROJECT=demo`다. 두 값 중 하나라도 없거나 공백뿐이면 AWS 호출 전에 `RuntimeError`로 중단한다.
- `{"project":"other"}`, `{"region":"other"}`, 배열, null 등은 AWS 호출 전에 `ValueError`로 거부한다.
- 반환값은 CLI가 저장하는 스키마 3 보고서다. [전체 조회 성공](../examples/after.json)과 [일부 조회 실패](../examples/partial.json) 예시에서 scope, scanned_at, scans를 확인할 수 있다. 실행 시각은 호출마다 달라질 수 있다.
- 한 유형의 조회가 실패하면 그 유형에만 `unknown`과 오류 코드를 기록한다. 계정 확인 자체가 실패하면 호출이 실패하며 빈 보고서를 생성하지 않는다.

## 개발 API

[브라우저 인증 설계 결정](adr/0003-browser-access.md)에 경로별 접근 권한과 배포 검증 조건을 정리했다.

`POST /scans`는 인증된 운영자의 `{}` 요청을 받아 위 보고서를 반환한다. 일부 유형을 확인하지 못해도 보고서가 있으면 HTTP 200으로 전달한다. 화면은 반드시 각 유형의 상태를 읽고 [인수 조건](acceptance.md)에 따라 조회 실패를 표시한다.

| 상황 | 응답 |
| --- | --- |
| 허용하지 않는 입력 | 400 · INVALID_REQUEST |
| 인증 누락 또는 권한 부족 | 401 또는 403 |
| 운영자 그룹 미가입 또는 권한 부족 | 403 |
| 범위 내 이력 없음 | 404 |
| 보고서 비교 불가 | 409 |
| 점검 함수 오류 또는 AWS 호출 실패 | 502 |

API Gateway에서 거부된 요청은 게이트웨이의 기본 응답을 따른다. 외부 점검 요청마다 실행 ID를 새로 발급한다. 같은 ID의 내부 재시도만 중복 저장을 방지한다.

## 로컬 검증

저장소 루트에서 AWS 계정 없이 실행한다.

```sh
uv run --locked python -m unittest discover -s tests -p test_audit.py -k lambda -v
uv run --locked python -m unittest discover -s tests -p test_audit.py -k HandlerTest -v
```

첫 테스트는 EBS 점검 대상 1건, Elastic IP 조회 거부, NAT 및 스냅샷 0건을 두 번 재생한다. CLI 종료 코드 2와 함께 양쪽 보고서의 범위, 버전, 유형별 판정 일치를 확인한다. 나머지 두 테스트는 잘못된 입력과 설정에서 AWS 세션이 생성되지 않는지 확인한다.
