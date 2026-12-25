# ADR 0003 · 운영자 화면에서 점검과 이력 조회 권한을 어떻게 나눌까?

2026-12-16 설계 채택 · 12/17 개발 배포

운영자가 로그인하면 이전 결과를 조회할 수 있어야 한다. 새 점검은 별도 권한이 있는 운영자만 실행한다. 공개 포트폴리오에는 가상 데이터만 제공한다.

## 선택지와 결정

| 기준 | Lambda 함수 URL | API Gateway HTTP API |
| --- | --- | --- |
| 로그인 연동 | AWS_IAM을 쓰면 브라우저에서 임시 AWS 자격 증명과 요청 서명을 처리해야 한다. NONE을 쓰면 함수에서 토큰 검증을 직접 책임진다. | Cognito가 발급한 액세스 토큰을 JWT 권한 부여자로 검사한다. |
| 권한 분리 | 함수별 URL을 나누거나 함수 코드에서 경로와 권한을 구분한다. | 조회와 점검 경로에 서로 다른 OAuth 범위를 요구한다. |
| 운영 부담 | 엔드포인트 자체의 추가 요금이 없고 단일 함수 호출 구성이 단순하다. | API 요청 요금이 추가되며 경로, 통합, 권한 부여자와 로그인 설정을 관리한다. |

**API Gateway HTTP API와 Cognito 사용자 풀을 선택한다.** 운영자 브라우저가 AWS 요청 서명을 처리하지 않아도 되고, 두 종류의 권한을 Lambda 호출 전에 구분할 수 있다. 기존 IAM 역할로 단일 함수만 호출하는 내부 자동화로 요구가 줄면 함수 URL을 재검토한다.

근거는 AWS의 [함수 URL 접근 제어](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html), [호출 방식 비교](https://docs.aws.amazon.com/lambda/latest/dg/furls-http-invoke-decision.html), [HTTP API JWT 검증](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html) 문서다.

## 운영자 요청 흐름

1. 환경별로 운영자만 등록하는 사용자 풀과 비밀키 없는 브라우저 클라이언트를 구성한다. [인증 코드와 PKCE](https://docs.aws.amazon.com/cognito/latest/developerguide/using-pkce-in-authorization-code.html)로 로그인하고 등록된 콜백 주소와 state를 확인한다.
2. 브라우저는 Authorization 헤더에 Bearer 액세스 토큰을 보낸다. HTTP API는 환경별 발급자와 대상 클라이언트, 서명, 유효 시간 및 경로별 필수 범위를 검사한다.
3. 조회 경로는 `audit/read`, 점검 경로는 `audit/scan`을 요구한다. 운영자별 실행 권한은 어댑터가 토큰의 `cognito:groups`에서 `operators` 소속까지 확인한다. 클라이언트가 요청한 OAuth 범위만으로 실행 권한을 부여하지 않는다.
4. 어댑터는 범위를 서버 설정과 계정 정보로 고정한다. 조회 역할은 전용 테이블 GetItem·Query만 허용하고, 점검 함수에는 기존 PutItem 권한을 유지한다. 브라우저에서 내부 함수를 직접 호출하는 경로는 열지 않는다.

| 예정 경로 | 용도 | 필수 조건 |
| --- | --- | --- |
| GET /runs | 최근 실행 ID 목록 | audit/read |
| GET /runs/{run} | 개별 보고서 | audit/read |
| POST /comparisons | 본문에 before와 after 실행 ID만 전달 | audit/read |
| POST /scans | 서버에서 실행 ID를 생성해 점검 요청 | audit/scan 및 operators 그룹 |

실행 ID의 `#`는 경로에 넣을 때 `%23`으로 인코딩한다. 비교는 요청 순서를 보존한다. CORS 허용 출처는 환경별 운영자 화면으로 한정하고 모든 업무 경로에 인증을 적용한다.

## 배포 시 확인할 조건

- 토큰 누락, 만료, 다른 환경 토큰과 조회 전용 사용자의 점검 요청이 거부되며 점검 함수 호출이 발생하지 않는다.
- 본문에 계정, 리전, 프로젝트를 추가하면 400으로 거부한다. 타 범위·만료·미존재 이력에는 같은 404 응답을 사용한다.
- 유효한 운영자가 점검을 실행하고 같은 범위의 이력을 비교할 수 있다. 공개 데모는 운영 API를 호출하지 않는다.
- 사용자 풀은 TOTP MFA가 필수다. 첫 로그인에서 인증 앱을 등록하고, 이후 로그인마다 6자리 코드를 입력해야 토큰을 받는다. 2026-12-26 개발 계정에서 [등록, 로그인, 거부](../dev-deployment.md#운영자-mfa-로그인-확인)를 확인했다.

[개발 환경에서 확인한 항목과 남은 검증 범위](../dev-deployment.md)를 기록했다. 현재 비용 추정에는 API Gateway와 Cognito 요금이 포함되지 않았다.
