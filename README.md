# AWS Lab Audit

[![test](https://github.com/yeopjoonhyun/aws-lab-audit/actions/workflows/test.yml/badge.svg)](https://github.com/yeopjoonhyun/aws-lab-audit/actions/workflows/test.yml)

**실습을 정리한 뒤 "남은 리소스가 없다"와 "확인하지 못했다"를 구분해 주는 읽기 전용 AWS 점검 도구입니다.**

## 고객 문제

AWS 실습 운영자는 Terraform으로 정리한 뒤에도 EBS 볼륨, Elastic IP, NAT 게이트웨이, EBS 스냅샷처럼 요금이 나오는 리소스가 남았는지 확인해야 합니다. 조회 권한이 없어 0건으로 보이는 경우와 실제로 0건인 경우가 섞이면 정리가 끝났다고 잘못 판단합니다. 지금까지는 담당자가 CLI로 만든 JSON 두 개를 직접 찾아 비교했습니다.

목표는 운영자가 브라우저에서 같은 프로젝트의 두 실행을 골라 **무엇이 남았고 무엇을 확인하지 못했는지** 근거와 함께 3분 안에 설명하는 것입니다. 도구는 조회하고 판정할 뿐 리소스를 지우지 않습니다. [대안 세 가지와 선택 이유](docs/roadmap.md#첫-설계-결정--무엇을-클라우드로-옮길까)

## 최종 구조

```mermaid
flowchart TB
  operator["운영자 브라우저"] <-->|"로그인 · PKCE"| pool["Cognito"]
  operator -->|"액세스 토큰"| gw["API Gateway<br/>JWT 확인 · 초당 2건"]
  gw --> api["API Lambda<br/>입력 검사 · 이력 비교"]
  api -->|"실행 ID"| scan["점검 Lambda<br/>범위는 배포 설정에 고정"]
  api -->|"GetItem · Query"| db[("DynamoDB 이력<br/>30일 TTL")]
  scan -->|"PutItem"| db
  scan -->|"Describe 5종"| ec2["STS · EC2<br/>조회만"]
  scan -.->|"오류 경보"| alarm["CloudWatch<br/>EventBridge · SQS"]
```

- 계정, 리전, Project 범위는 배포 설정에 고정합니다. 요청에서 범위를 바꾸려 하면 400으로 거부합니다.
- 점검 Lambda는 EC2 Describe 다섯 가지와 자기 테이블 쓰기만 할 수 있습니다. 판정 코드는 아래 CLI와 같습니다.
- 공개 데모는 API에 연결하지 않습니다. 실제 계정 번호가 없는 가상 보고서만 담습니다.
- 시드니 개발 환경에서 배포·검증한 뒤 매번 철거했습니다. 운영 환경은 [오프라인 계획 검사](infra/check_plans.py)만 마쳤습니다.

## 가상 데이터로 3분 시연

![부분 조회 실패와 점검 대상이 함께 표시된 운영자 화면의 가상 사례](docs/operator-demo.png)

AWS 계정 없이 재현할 수 있습니다. 첫 터미널에서 서버를 띄우고 두 번째 터미널에서 Chrome 자동 시연을 실행합니다.

```sh
uv run --locked python dashboard/build.py
npm ci --prefix dashboard --ignore-scripts
python3 dashboard/operator/serve.py --test          # 첫 터미널
node dashboard/operator/check.cjs --rehearse --show # 두 번째 터미널
```

| 시간 | 보여 주는 장면 | 오해하기 쉬운 점 |
| --- | --- | --- |
| 0~60초 | 변화 없는 두 실행에서 점검 대상 4건 | 변화가 없어도 남은 리소스는 남아 있음 |
| 60~120초 | 잔존 1건, Elastic IP 조회 불가, 범위에서 사라진 2건 | `AccessDenied`는 0건이 아님 |
| 120~180초 | 점검 대상 0건, 사라진 4건, 유지 2건 | 태그 변경으로도 사라질 수 있어 삭제를 확정하지 않음 |

[운영자 화면과 실계정 로그인 검증](dashboard/operator/README.md) · [서버 없이 여는 비교 화면](dashboard/README.md)

## 성공 기준과 검증 기록

| 성공 기준 | 결과 | 근거 |
| --- | --- | --- |
| 같은 입력에서 CLI와 서비스 판정 일치 | 모의 AWS 응답으로 범위, 버전, 유형별 판정이 일치함 | [로컬 검증](docs/serverless.md#로컬-검증) |
| 조회 실패와 빈 결과 구분 | 부분 실패는 종료 코드 `2`. 조회하지 못한 유형을 0건으로 세지 않음 | [인수 조건](docs/acceptance.md) · [ADR 0001](docs/adr/0001-scan-completeness.md) |
| 인증되지 않은 요청 차단 | 토큰 없는 네 경로 401, 권한 없는 점검 403, 범위 변경 400 | [개발 API 실계정 검증](docs/dev-deployment.md) |
| Terraform 재배포와 철거 재현 | 리소스 30개 생성·철거를 2회 반복하고 이력 4건 대조 | [재배포 검증](docs/redeployment.md) |
| 저장 장애 복구 | 목표 5분, 실측 8.54초. 확인된 이력 손실 0건 | [복구 실험](docs/history-recovery.md) |
| 비용 | 월 3,000회 기준 약 $0.138 추정. 실제 청구액과는 대조하지 않음 | [실측 기반 월비용](docs/cost.md) |

[Well-Architected 자체 점검](docs/well-architected.md)에서 운영 배포 전에 고칠 세 가지를 정했습니다. 운영자 MFA, 경보의 사람 전달, 이력 테이블의 특정 시점 복구입니다. 세 가지 모두 코드에 반영했고, MFA는 [개발 계정에서 로그인까지 확인](docs/dev-deployment.md#운영자-mfa-로그인-확인)했습니다.

설계 결정: [2주 계획](docs/roadmap.md) · [이력 조회 ADR 0002](docs/history.md) · [운영자 인증 ADR 0003](docs/adr/0003-browser-access.md) · [모의 장애](docs/recovery-drill.md) · [Bedrock 요약을 쓰지 않은 이유](docs/bedrock.md)

## CLI 한눈에 보기

같은 판정 코드를 로컬 CLI로도 실행할 수 있습니다. 서버리스 구성 없이 정리 전후 JSON 두 장으로 비교합니다.

![AWS Lab Audit 아키텍처. 로컬 CLI가 AWS STS로 계정을 확인하고 EC2 API로 리소스를 조회합니다. CLI가 응답을 판정해 정리 전후 JSON을 저장하고 compare가 두 보고서를 로컬에서 비교합니다.](docs/architecture.png)

| 항목 | 내용 |
| --- | --- |
| 점검 대상 | EBS 볼륨, Elastic IP, NAT 게이트웨이, EBS 스냅샷 |
| 비용 계산 | 하지 않음. 남은 리소스와 판단 근거만 보여 줌 |
| 점검 범위 | 계정 1개, 리전 1개, `Project` 태그 값 1개 |
| 필요한 권한 | `ec2:DescribeVolumes`, `ec2:DescribeAddresses`, `ec2:DescribeNatGateways`, `ec2:DescribeSnapshots`, `ec2:DescribeImages` |
| 출력 | JSON 보고서, 터미널 요약, 종료 코드 |
| 검증 | 자동 테스트 57개, CLI 실계정 검증 4회, GitHub Actions |

## 판정 규칙

리소스마다 상태와 판단 근거를 함께 기록합니다. 연결 상태만으로 삭제 여부를 정할 수는 없어서, 도구는 지우지 않고 판정만 합니다.

| 판정 | EBS 볼륨 | Elastic IP | NAT 게이트웨이 | EBS 스냅샷 |
| --- | --- | --- | --- | --- |
| 점검 대상 | `available`이고 연결 없음 | 연결 정보 없음 | `available` | `completed`이고 내 AMI가 쓰지 않음 |
| 연결됨 | `in-use` | 연결 ID, 네트워크 인터페이스, 인스턴스 중 하나 있음 | 해당 없음 | 내 AMI가 사용 중 (AMI ID 기록) |
| 상태 확인 필요 | 그 밖의 상태 | 해당 없음 | `pending`, `deleting` | `pending` 등 그 밖의 상태 |
| 유지 예외 | `Keep=true` 태그 | `Keep=true` 태그 | `Keep=true` 태그 | `Keep=true` 태그 |
| 보고서에서 제외 | 다른 `Project` 값 | 다른 `Project` 값 | 다른 `Project` 값, `deleted`, `failed` | 다른 `Project` 값, 다른 계정 소유 |

- NAT 게이트웨이는 트래픽이 없어도 켜져 있는 동안 시간당 요금이 나오므로 `available`이면 점검 대상입니다. 삭제를 마친 `deleted`와 생성에 실패한 `failed`는 AWS가 한동안 계속 돌려주지만 요금이 나오지 않아 제외합니다.
- AMI가 쓰고 있는 스냅샷은 AMI를 먼저 등록 해제해야 지울 수 있어서 "연결됨"으로 구분합니다. 스냅샷은 내 계정 소유만 조회합니다. 소유자를 지정하지 않으면 리전의 모든 공개 스냅샷까지 함께 돌아옵니다.
- 내 AMI 목록을 읽지 못하면 스냅샷이 지워도 되는지 판단할 수 없으므로, 스냅샷 유형 전체를 확인 불가로 기록합니다.
- EC2 태그 필터는 와일드카드를 해석하므로, 조회 뒤 `Project` 태그 값을 다시 정확히 비교합니다.
- 한 유형의 조회가 실패하면 그 유형만 확인 불가로 기록하고, 전후 비교에서 건너뜁니다.
- 공인 IP 주소 값과 EBS 데이터 본문은 보고서에 넣지 않습니다.

## 실행

Python 3.11 이상과 uv가 필요합니다.

### AWS 계정 없이

```sh
uv sync
uv run aws-lab-audit compare examples/before.json examples/after.json
```

연결되지 않은 EBS 볼륨, Elastic IP, 켜져 있던 NAT 게이트웨이, 쓰지 않는 스냅샷이 이후 보고서에서 사라집니다. `Keep=true` 볼륨과 AMI가 쓰는 스냅샷은 그대로 남습니다. 예제의 계정과 리소스 ID는 가상 값입니다.

### 내 실습 환경에서

![AWS 실습 정리 전후 점검 순서. 정리 전 scan으로 before.json을 저장하고, 실습 리소스를 정리한 뒤 같은 계정·리전·Project 태그로 다시 scan해 after.json을 저장합니다. compare로 같은 버전의 두 보고서를 비교합니다.](docs/workflow.png)

AWS CLI나 SDK가 쓸 수 있는 인증을 먼저 설정합니다. 이름이 지정된 프로필은 `--profile`로 고릅니다.

```sh
mkdir -p reports

uv run aws-lab-audit scan \
  --region ap-southeast-2 --project my-lab --profile my-profile \
  --output reports/before.json

# 실습 환경을 정리한 뒤 같은 계정, 리전, Project 값으로 다시 조회합니다.
uv run aws-lab-audit scan \
  --region ap-southeast-2 --project my-lab --profile my-profile \
  --output reports/after.json

uv run aws-lab-audit compare reports/before.json reports/after.json
```

리소스에 `Project=my-lab` 태그가 있어야 점검 범위에 들어갑니다. 보고서에서 사라진 항목은 삭제되었거나 `Project` 태그가 바뀌었을 수 있습니다. `scan`은 이미 있는 보고서 파일을 덮어쓰지 않습니다. 쓰기 오류가 발생하면 이번 실행에서 만든 불완전한 파일을 지워 같은 경로로 재시도할 수 있게 합니다. 실제 계정 번호와 리소스 ID가 담긴 JSON은 공유하기 전에 가려 주세요.

### GitHub Actions에서 Terraform 정리 후 확인

기존 Terraform 정리 작업의 `steps` 목록에서 정리 단계 다음에 아래 단계를 추가합니다. 해당 작업에 AWS 인증이 설정되어 있고 위 표의 EC2 조회 권한이 있어야 합니다. `AWS_REGION`과 `AUDIT_PROJECT`는 실습 리전과 실제 `Project` 태그 값으로 바꿉니다.

```yaml
- name: Check out AWS Lab Audit
  uses: actions/checkout@v7.0.1
  with:
    repository: yeopjoonhyun/aws-lab-audit
    ref: v0.6.0
    path: _aws-lab-audit
    persist-credentials: false
- name: Set up uv
  uses: astral-sh/setup-uv@v10.4.2
  with:
    python-version: "3.13"
- name: Check for leftover resources
  id: audit
  working-directory: _aws-lab-audit
  env:
    AWS_REGION: ap-southeast-2
    AUDIT_PROJECT: my-lab
  run: |
    mkdir -p reports
    uv run --locked aws-lab-audit scan --region "$AWS_REGION" \
      --project "$AUDIT_PROJECT" --fail-on-review --output reports/after.json
- name: Upload audit report
  if: ${{ !cancelled() && (steps.audit.outcome == 'success' || steps.audit.outcome == 'failure') && hashFiles('_aws-lab-audit/reports/after.json') != '' }}
  uses: actions/upload-artifact@v7.0.2
  with:
    name: aws-lab-audit-after
    path: _aws-lab-audit/reports/after.json
    retention-days: 7
```

점검이 코드 `2`나 `3`으로 실패해도 보고서 파일이 있으면 실행 결과의 **Artifacts**에서 내려받을 수 있습니다. JSON에 실제 계정 번호와 리소스 ID가 들어가므로 비공개 저장소에서 이 예제를 사용하세요. [GitHub Actions 상태 검사 함수](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions#status-check-functions) · [보고서 업로드 동작](https://github.com/actions/upload-artifact/tree/v7.0.2)

## 보고서와 종료 코드

[점검 결과별 인수 조건과 재현 방법](docs/acceptance.md)

보고서에는 계정, 리전, `Project` 값과 조회 시각이 함께 기록되고, `compare`는 이 범위가 같은 보고서끼리만 비교합니다. 결과는 "새로 조회됨", "이 태그 범위에서 더 이상 조회되지 않음", "변경", "변경 없음"으로 나뉩니다.

CI나 스크립트에서 비교 결과를 읽으려면 `--json`을 사용하세요. 표준 출력에 입력 보고서 버전(`report_schema_version`), 점검 범위(`scope`), 리소스 유형별 비교 결과(`changes`)가 담긴 JSON을 출력합니다. 종료 코드 `2`나 `3`인 경우에도 비교 결과를 읽을 수 있습니다.

```sh
uv run aws-lab-audit compare --json examples/before.json examples/after.json
```

비교가 가능한 유형은 `status: "ok"`와 `added`, `no_longer_visible`, `changed`, `unchanged` 목록을 가집니다. 비교 불가 유형은 `status: "unknown"`과 양쪽 조회 결과(`before`, `after`)를 표시합니다.

보고서 형식은 버전 3입니다. 예전 보고서도 같은 버전끼리는 계속 비교할 수 있고, 버전이 다른 보고서끼리는 비교를 거부합니다.

`compare`는 잘못된 입력에 종료 코드 `1`을 반환합니다. JSON 구문 오류에는 파일 경로와 줄·열을 표시하고, 보고서 형식 오류에는 어느 쪽 보고서가 잘못됐는지 표시합니다.

CI에서 정리 완료 여부를 확인하려면 정리 후 `scan` 명령에 `--fail-on-review`를 추가하세요. 조회가 완료되고 점검 대상이 하나라도 있으면 JSON 보고서를 저장한 뒤 코드 `3`으로 종료합니다. `Keep=true`는 유지 예외로 처리하며, 조회에 실패한 유형이 있으면 코드 `2`가 우선합니다.

이미 저장한 보고서로 확인할 때는 `compare`에 같은 옵션을 사용하세요. 비교 결과를 출력하고, 정리 후 보고서에 점검 대상이 있으면 코드 `3`을 반환합니다. 두 보고서 중 하나라도 조회가 불완전하면 코드 `2`가 우선합니다.

```sh
uv run aws-lab-audit compare --fail-on-review reports/before.json reports/after.json
```

| 버전 | 들어 있는 유형 |
| --- | --- |
| 1 | EBS 볼륨, Elastic IP |
| 2 | 버전 1 + NAT 게이트웨이 |
| 3 | 버전 2 + EBS 스냅샷 |

| 코드 | 의미 |
| --- | --- |
| 0 | 요청한 조회 또는 비교 완료. 점검 대상 유무는 보고서에 표시 |
| 1 | 인증, 입력 파일, 출력 파일, 보고서 형식이나 범위 오류 |
| 2 | 조회 또는 비교가 불완전함. 확인 불가 항목은 따로 확인 필요 |
| 3 | `--fail-on-review`를 사용했고 조회 결과 또는 정리 후 보고서에 점검 대상이 남아 있음 |

## 검증

### 자동 테스트

```sh
uv run python -m unittest discover -s tests -v
```

botocore `Stubber`로 AWS 응답을 모의해 페이지 조회, 태그 범위, 보관 예외, NAT 상태 분류, 스냅샷의 AMI 연결, 권한 오류, 보고서 버전, 정리 전후 비교를 검사합니다. GitHub Actions가 `main` 푸시와 모든 PR에서 Python 3.11과 3.13으로 이 테스트를 실행하고, 아래 실계정 증거로 비교 결과가 그대로 재현되는지도 확인합니다.

### 실계정 검증

`ap-southeast-2`에서 `Project` 태그를 붙인 테스트 리소스를 잠깐 만들고, Describe 권한만 가진 IAM 역할로 조회했습니다. 같은 역할로 볼륨 생성을 시도하면 `UnauthorizedOperation`으로 거부됩니다.

| 날짜 | 대상 | 보고서 | 결과 | 리소스 유지 시간 |
| --- | --- | --- | --- | --- |
| 2026-11-28 | 1 GiB 볼륨 2개(1개 `Keep=true`), Elastic IP 1개 | 버전 1 | 삭제한 볼륨과 EIP는 "더 이상 조회되지 않음", Keep 볼륨은 "변경 없음". AWS CLI 직접 조회와 일치 | 약 1분 |
| 2026-11-29 | private NAT 게이트웨이 1개 | 버전 2 | `available`은 점검 대상, `deleting`은 상태 확인 필요. 삭제 후 AWS가 `deleted`로 돌려줘도 보고서에서는 빠짐 | 약 4분 |
| 2026-11-30 | 스냅샷 2개, 그중 1개로 등록한 AMI | 버전 3 | AMI가 쓰는 스냅샷은 "연결됨"이고 AWS도 삭제를 `InvalidSnapshot.InUse`로 거부. AMI 해제 뒤 같은 스냅샷이 "점검 대상"으로 변경 | 약 4분 |
| 2026-12-04 | 1 GiB gp3 볼륨 1개 | 버전 3 | `--fail-on-review`가 정리 전 `3`, 정리 후 `0`을 반환. 두 실행 모두 JSON 저장 | 약 14초 |

네 번 모두 마지막 조회에서 남은 리소스가 없었습니다. 절차와 성공 기준은 [`docs/real-account-check.md`](docs/real-account-check.md)에 있고, 초기 세 검증의 계정 번호와 리소스 ID를 가린 보고서는 [`docs/evidence/`](docs/evidence/), [`docs/evidence/nat/`](docs/evidence/nat/), [`docs/evidence/snapshot/`](docs/evidence/snapshot/)에 있습니다.

### GitHub Actions 실습 결과

2026-12-06에 비공개 Terraform 실습 저장소의 GitHub Actions에서 [`v0.3.0`](https://github.com/yeopjoonhyun/aws-lab-audit/releases/tag/v0.3.0)을 검증했습니다. 비교 작업에는 이전 실습에서 저장한 정리 전후 JSON을 재사용했습니다.

| 검증 | 결과 |
| --- | --- |
| 점검 대상이 남은 보고서에 `compare --fail-on-review` 실행 | 기존 EBS 볼륨이 점검 대상으로 표시되고, 종료 코드 `3`으로 작업 실패 |
| 정리 전후 보고서에 `compare --fail-on-review` 실행 | EBS 볼륨이 해당 태그 범위에서 더 이상 조회되지 않는 것으로 표시되고, 종료 코드 `0`으로 작업 성공 |
| 실제 AWS에 `scan --fail-on-review` 실행 | 읽기 전용 조회와 JSON 아티팩트 업로드 성공. 내려받은 보고서에서 남은 리소스 0개 확인 |

2026-12-10에 같은 실습 저장소를 [`v0.3.1`](https://github.com/yeopjoonhyun/aws-lab-audit/releases/tag/v0.3.1)로 갱신하고 저장된 보고서로 비교를 다시 실행했습니다. 점검 대상이 남은 경우 종료 코드 `3`, 정리된 경우 `0`을 확인했습니다.

공개 wheel을 설치해 잘린 JSON은 파일 경로와 줄·열을, 지원하지 않는 버전은 어느 쪽 보고서가 잘못됐는지 표시하고 모두 종료 코드 `1`을 반환하는지 확인했습니다. 모의 쓰기 오류 테스트에서는 불완전한 파일이 삭제되어 같은 경로로 재시도할 수 있었고, 이미 저장된 보고서는 보존됐습니다.

2026-12-12에는 같은 실습 저장소에서 `compare --json --fail-on-review`를 실행했습니다. 샘플 보고서와 기존 AWS 점검 보고서를 사용해 새 AWS 리소스 생성 없이 네 가지 경우를 검증했습니다. [v0.4.0 릴리스](https://github.com/yeopjoonhyun/aws-lab-audit/releases/tag/v0.4.0)

| 비교 입력 | 종료 코드 | 내려받은 `compare.json`에서 확인한 내용 |
| --- | --- | --- |
| 정리 전후 샘플 | `0` | 샘플 EBS 볼륨이 `changes.ebs.no_longer_visible`에 기록됨 |
| 점검 대상이 남은 샘플을 양쪽 입력으로 사용 | `3` | 기존 EBS 볼륨이 `changes.ebs.unchanged`에 `review` 상태로 기록됨 |
| 정리 후 Elastic IP 조회 실패를 모의한 샘플 | `2` | `changes.eip.status`는 `unknown`, `before`는 `ok`, `after`는 `AccessDenied`로 기록됨 |
| 기존 AWS 점검 보고서를 양쪽 입력으로 사용 | `0` | 모든 리소스 유형의 비교 상태가 `ok`이며 비교 목록이 모두 비어 있음 |

네 실행 모두 스키마 버전 `3`과 점검 범위가 담긴 `compare.json`을 생성했습니다. 종료 코드 `2`와 `3`으로 작업이 실패한 경우에도 `aws-lab-audit-comparison` 아티팩트가 업로드됐으며, 보관 기간은 7일입니다.

## 저장소 구조

```text
src/aws_lab_audit/
  audit.py        조회, 판정, 보고서 검사, 전후 비교
  history.py      DynamoDB 실행 이력 저장 및 조회
  handler.py      Lambda 점검 진입점
  api.py          인증된 HTTP 요청 처리
  cli.py          scan · compare 명령, 출력, 종료 코드
tests/            모의 AWS 테스트
examples/         AWS 계정 없이 비교해 볼 샘플 보고서
dashboard/        가상 데이터 비교 화면과 operator/ 운영자 화면
infra/            Terraform 개발·운영 환경과 공용 audit 모듈
experiments/      월비용 계산기와 Bedrock 요약 비교 실험
docs/
  architecture.*  CLI 구조도 (python3 docs/architecture.py로 다시 생성)
  well-architected.md  여섯 관점 자체 점검과 개선 순위
  workflow.*      정리 전후 점검 순서 그림과 SVG 원본
  real-account-check.md
  evidence/       가린 실계정 증거
```

변경 기록은 [`CHANGELOG.md`](CHANGELOG.md)에 있습니다.
