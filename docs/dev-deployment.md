# 개발 API 배포와 권한 검증

2026-12-17 시드니 개발 환경에서 확인했다. 운영 리소스는 생성하지 않았다. API 주소, 실제 계정 번호, 토큰과 점검 보고서는 공개 문서에서 제외한다.

## 실제 요청 결과

테스트용 Cognito 사용자를 만들고 인증 코드와 PKCE로 로그인했다. 같은 사용자를 operators 그룹에 추가하고 새로 로그인해 권한 차이를 검증했다. 마지막에 테스트 사용자를 삭제했다.

| 요청 | 관찰 결과 |
| --- | --- |
| 토큰 없이 목록·개별 이력·비교·점검 호출 | 네 경로 모두 401 |
| 그룹 미가입 상태에서 목록 조회 후 점검 요청 | 조회 200, 점검 403 |
| 조회 쿼리 또는 점검 본문에 임의 Project 추가 | 두 요청 모두 400 |
| operators 가입 후 빈 객체로 점검 두 번 요청 | 두 요청 모두 200, 각 실행에서 네 유형 모두 조회 성공 |
| 최신 실행 목록, 개별 보고서, 두 실행 비교 | 모두 200 |

점검 대상은 별도 실습 태그 `aws-lab-audit-demo`로 고정했다. 조회 성공은 리소스가 남지 않았다는 의미가 아니다. 점검 이력은 30일 TTL, 로그 보관은 7일로 설정했다. 만료 토큰과 다른 환경에서 발급한 토큰은 이번 실계정 시험 범위에서 제외했다.

## 운영자 MFA 로그인 확인

2026-12-26 시드니 개발 계정에 30개 리소스를 다시 배포하고, 임시 사용자 한 명으로 관리형 로그인 화면을 Chrome에서 자동 조작했다. 인증 앱 대신 화면에 표시된 키로 TOTP 코드를 계산했다. 계산 코드는 RFC 6238 시험값과 먼저 대조했다.

| 시도 | 관찰 결과 |
| --- | --- |
| 첫 로그인에서 비밀번호만 입력 | 인증 앱 등록 화면으로 이동, 인증 코드 미발급 |
| 등록 화면에 틀린 TOTP 입력 | 거부, 인증 코드 미발급 |
| 등록 화면에 올바른 TOTP 입력 | 토큰 발급, 목록 조회 200 |
| 등록 후 비밀번호만 입력 | TOTP 입력 화면에서 멈춤, 인증 코드 미발급 |
| TOTP 입력을 건너뛰고 인증 주소를 다시 열기 | 로그인 화면으로 돌아감, 인증 코드 미발급 |
| 등록 후 틀린 TOTP 입력 | 거부, 인증 코드 미발급 |
| 등록 후 올바른 TOTP 입력 | 토큰 발급, 목록 조회 200 |
| 토큰 없이 목록 조회 | 401 |
| 비밀번호를 Cognito API에 직접 전송 | 400 InvalidParameterException |

마지막 행은 클라이언트가 비밀번호 직접 로그인 방식을 허용하지 않아 거부된 결과이며 MFA 자체의 거부는 아니다. 점검 요청은 보내지 않았고 이력 테이블은 비어 있었다. 휴대폰 인증 앱의 QR 등록, 기기 분실 시 재등록, 운영자 화면을 통한 로그인은 시험하지 않았다. 확인 후 생성 목록과 일치하는 철거 계획으로 30개를 모두 삭제하고 상태와 서비스별 조회로 부재를 확인했다.

## 배포 경계

인프라 생성은 개발 계정에서 Terraform으로 수행했다. [배포 워크플로](../.github/workflows/deploy-dev.yml)는 main에서 수동 실행하며 기존 개발 Lambda 두 개의 소스 패키지만 갱신한다. GitHub의 dev 환경은 main 브랜치로 제한했다. [OIDC 신뢰 정책](../infra/dev/deploy.tf)은 이 저장소의 고정 ID가 포함된 dev 환경 subject와 sts.amazonaws.com audience를 검사한다. [GitHub OIDC 안내](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)

1. dev 환경이 없는 작업은 같은 역할을 요청해 STS AccessDenied를 받아야 통과한다. 다른 종류의 오류나 예상 밖의 성공은 배포를 차단한다.
2. dev 작업은 15분 세션으로 두 함수 코드를 갱신한다. 각 함수의 CodeSha256과 업로드한 ZIP 해시가 같아야 통과한다.
3. [첫 실행](https://github.com/yeopjoonhyun/aws-lab-audit/actions/runs/49997037237)에서 상태 확인 명령이 GetFunction 권한을 요구했다. 기존 GetFunctionConfiguration을 쓰는 대기 명령으로 교체했다. [재실행](https://github.com/yeopjoonhyun/aws-lab-audit/actions/runs/49997191763)에서 거부 검증과 두 함수 해시 확인이 모두 통과했다.

## 재현과 유지 관리

- [오프라인 검사](history.md#재현과-철거)로 먼저 검증한다. 빈 상태 기준 dev 25개, prod 23개가 생성 대상이다. 차이는 개발 전용 배포 역할과 인라인 정책이다.
- 기존 개발 환경은 `infra/dev`의 로컬 상태로 관리한다. 이 상태 파일을 잃어버린 경우 새로 적용하기 전에 기존 리소스를 대조한다. 개발 계정에 GitHub OIDC 공급자가 있어야 한다. 다른 저장소에서는 해당 저장소의 subject로 신뢰 조건을 변경한다.
- 개발 입력은 Git에서 제외한 `infra/dev/dev.auto.tfvars`의 account_id와 project다. 로그인 콜백은 `http://localhost:5173/callback`이다. 운영 구성에는 별도 HTTPS origin이 필요하다.
- 저장소 시크릿 AUDIT_DEV_ROLE에는 Terraform 출력 deploy_role을 사용한다. 장기 AWS 키는 저장하지 않는다. 재배포는 `gh workflow run deploy-dev.yml --ref main`으로 시작한다.
- API 주소는 `terraform -chdir=infra/dev output -raw endpoint`로 확인한다. [API 호출 규약](serverless.md)에 따라 위 표를 재시험한다. 실습 종료 시 [철거 절차](history.md#재현과-철거)에 따라 Cognito, API Gateway와 배포 역할도 확인한다. GitHub 설정과 기존 OIDC 공급자는 Terraform 관리 범위 밖이다.
