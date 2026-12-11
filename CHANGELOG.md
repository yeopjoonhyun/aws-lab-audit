# 변경 기록

## v0.4.0

### 추가

- `compare --json`이 입력 보고서 버전, 점검 범위, 리소스 유형별 비교 결과를 표준 출력에 JSON으로 표시합니다. 비교 불가 코드 `2`나 점검 대상 잔존 코드 `3`에서도 결과를 읽을 수 있습니다.

## v0.3.1

### 수정

- `scan`에서 쓰기 오류가 발생하면 이번 실행의 불완전한 보고서를 정리해 같은 경로로 다시 저장할 수 있습니다. 기존 보고서는 보존합니다.
- `compare`에서 잘린 JSON의 파일 경로와 줄·열을 표시합니다. 보고서 형식 오류에는 이전·이후 보고서를 구분해 표시하고, 지원하지 않는 보고서 버전은 종료 코드 `1`로 처리합니다.

## v0.3.0

### 추가

- `compare --fail-on-review`로 저장된 보고서 두 개를 비교하고, 이후 보고서에 점검 대상이 남아 있으면 종료 코드 `3`을 반환합니다. 어느 한쪽의 조회가 불완전하면 코드 `2`가 우선합니다.

### 변경

- CI와 README의 GitHub Actions 예제를 Node.js 24 기반 액션으로 갱신했습니다.

## v0.2.0

### 추가

- `scan --fail-on-review`가 점검 대상이 남아 있으면 JSON 보고서를 저장한 뒤 종료 코드 `3`을 반환합니다. 일부 조회가 실패하면 코드 `2`가 우선합니다.
- Terraform 정리 후 점검을 실행하고 JSON 보고서를 보관하는 GitHub Actions 예제를 README에 추가했습니다.

### 검증

- 실습 계정에서 1 GiB EBS 볼륨을 조회해 정리 전 코드 `3`, 삭제 후 코드 `0`과 두 JSON 보고서 저장을 확인했습니다.

## v0.1.0

### 2026-11-30

#### 추가

- EBS 스냅샷 점검을 추가했습니다. 내 계정 소유 스냅샷만 조회하고, 내 AMI가 쓰는 스냅샷은 AMI ID와 함께 "연결됨"으로 표시합니다. `completed`이고 AMI가 쓰지 않으면 점검 대상입니다. AMI 목록을 읽지 못하면 스냅샷 유형 전체를 확인 불가로 기록합니다. 필요한 권한은 `ec2:DescribeSnapshots`, `ec2:DescribeImages`입니다.
- 실제 스냅샷 2개와 AMI 1개를 약 4분 동안 만들어 검증했습니다. AMI가 쓰는 스냅샷은 "연결됨"으로 나오고 AWS도 삭제를 거부했으며, AMI를 해제하자 "점검 대상"으로 바뀌었습니다. 가린 증거는 [`docs/evidence/snapshot/`](docs/evidence/snapshot/)에 있고, CI가 비교 결과 재현을 확인합니다.

#### 변경

- 보고서 형식을 버전 3으로 올렸습니다. 버전 1, 2 보고서도 같은 버전끼리는 계속 비교할 수 있습니다.

### 2026-11-29

#### 추가

- NAT 게이트웨이 점검을 추가했습니다. `available`은 점검 대상, `pending`과 `deleting`은 상태 확인 필요, `Keep=true`는 유지 예외입니다. 요금이 나오지 않는 `deleted`와 `failed`는 제외합니다. 필요한 권한은 `ec2:DescribeNatGateways`입니다.
- 실제 private NAT 게이트웨이를 약 4분 동안 만들어 정리 전, 삭제 중, 삭제 후를 검증했습니다. 삭제된 NAT를 AWS가 `deleted`로 계속 돌려줘도 보고서에서는 빠지는 것을 확인했습니다. 가린 증거는 [`docs/evidence/nat/`](docs/evidence/nat/)에 있고, CI가 비교 결과 재현을 확인합니다.

#### 변경

- 보고서 형식을 버전 2로 올렸습니다. 버전 1 보고서끼리는 계속 비교할 수 있고, 버전이 다른 보고서끼리는 비교를 거부합니다.

### 2026-11-28

#### 추가

- 실계정 검증을 실행하고 계정 번호와 리소스 ID를 가린 증거를 [`docs/evidence/`](docs/evidence/)에 저장했습니다. 성공 기준 5개를 모두 충족했고, 테스트 리소스는 약 1분 동안만 존재했습니다. ([#1](https://github.com/yeopjoonhyun/aws-lab-audit/pull/1))
- README에 실계정 검증 요약을 추가했습니다. ([#1](https://github.com/yeopjoonhyun/aws-lab-audit/pull/1))
- GitHub Actions로 `main` 푸시와 PR마다 Python 3.11, 3.13에서 테스트를 실행합니다. 가린 증거로 비교 결과가 재현되는지도 확인합니다. README에 상태 배지를 추가했습니다. ([#2](https://github.com/yeopjoonhyun/aws-lab-audit/pull/2))

### 2026-11-27

#### 추가

- `scan`, `compare` 명령으로 EBS 볼륨과 Elastic IP를 읽기 전용으로 조회하고 정리 전후를 비교합니다. 모의 AWS 테스트 7개와 샘플 보고서를 포함합니다.
- 실계정 검증 체크리스트 [`docs/real-account-check.md`](docs/real-account-check.md)를 추가했습니다. 조회용 프로필은 새 액세스 키 없이 Describe 권한 두 개만 가진 IAM 역할을 사용합니다.
