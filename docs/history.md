# ADR 0002 · 실행 이력을 어떻게 조회할까?

2026-12-14 설계 채택. Terraform에 테이블을 정의했다. 12/15 Lambda 저장 경로와 Python 조회 함수를 구현하고 모의 DynamoDB에서 검증했다.

## 조회 패턴에서 키 도출하기

운영자는 지정된 범위에서 최근 점검을 고르고 두 시점의 결과를 비교한다. 단일 범위의 빈도는 하루 1~100회를 가정한다. 환경별 테이블에서 범위별로 묶고 실행 시각을 기준으로 정렬한다. 전역 목록이나 별도 인덱스는 두지 않는다.

| 속성 | 형식과 예시 | 선택 근거 |
| --- | --- | --- |
| 파티션 키 `scope` | 문자열 `000000000000#ap-southeast-2#demo` | STS 계정, 배포 리전, Project 원문을 순서대로 결합한다. 처음 두 구분자만 분리한다. |
| 정렬 키 `run` | 문자열 `2026-12-14T00:00:00.000000Z#<uuid>` | 요청 시작 UTC 시각과 UUID를 한 번 생성한다. 재시도는 같은 키를 재사용하고 동일 시각의 별도 요청은 구분한다. |
| `report` | 스키마 3 JSON 문자열 | CLI 비교 로직을 재사용한다. 실패 유형도 보존한다. |
| `expires_at` | 숫자, 시작 시각에서 30일 후의 Unix 초 | 실습 이력 보관 기간을 제한한다. |

1. 최근 목록은 서버가 구성한 scope로 Query하고 run 내림차순으로 읽는다. 만료 시각이 지난 항목을 제외하고 페이지가 비어도 다음 키가 있으면 계속 조회한다.
2. 두 시점은 같은 scope에서 선택한 두 run을 GetItem으로 가져온다. 없거나 만료된 보고서는 비교 불가로 처리한다. 저장된 범위와 버전을 확인한 뒤 기존 compare를 사용한다.
3. 저장 시 키가 없을 때만 PutItem을 허용한다. 동일 키 충돌 시 기존 보고서를 덮어쓰지 않는다. 이후 읽기 역할은 조회 용도로 별도 구성한다.

[DynamoDB 항목 한도](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Constraints.html)를 고려해 속성 이름과 키를 포함한 항목 크기가 350 KiB를 넘으면 저장을 거부하고 오류를 표시한다. 내용을 자르거나 성공 이력으로 처리하지 않는다. 초과가 반복되면 원문을 S3로 분리하는 안과 추가 권한·만료 관리 비용을 비교한다. [TTL 삭제 지연](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html)이 있으므로 읽기에서도 만료를 판정한다.

## 저장과 조회 검증

[history.py](../src/aws_lab_audit/history.py)의 `new_run()`을 최초 호출 전에 한 번 실행한다. 내부 호출자는 재시도할 때 같은 ID를 전달한다. 다시 점검하더라도 조건부 쓰기 충돌 시 최초 저장된 보고서를 반환한다. 최초 결과가 부분 실패여도 마찬가지다. 복구 후 새 상태를 기록하려면 새 ID를 발급한다. 테이블 오류는 호출자에게 전달한다.

조회 측은 신뢰할 수 있는 계정과 배포 설정으로 scope를 구성한다. `recent_runs(client, table, scope, limit=20)`은 최근 실행 ID 목록을 반환한다. `get_report(client, table, scope, run)`은 보고서를 검증하며 미존재 및 만료 시 None을 반환한다. 두 함수는 [개발 API](dev-deployment.md)에 연결했다.

```sh
uv run --locked python -m unittest discover -s tests -p test_history.py -v
```

[테스트](../tests/test_history.py)는 개발 의존성인 Moto로 임시 테이블을 만든다. 동일 ID로 부분 실패와 정상 결과를 차례로 저장해도 이력은 한 건이고 최초 결과가 유지된다. 빈 목록, 범위 분리, 만료된 첫 페이지, 크기 초과와 저장 실패도 검증한다.

## 저장된 두 실행 비교

`compare_runs(client, table, scope, before_run, after_run)`은 서버에서 정한 단일 범위로 두 보고서를 읽어 기존 compare에 전달한다. 선택한 순서대로 비교하며 결과의 report_schema_version, scope, changes는 CLI의 `compare --json`과 동일하다. 같은 실행 ID를 두 번 지정하면 ValueError가 발생한다.

다른 범위에만 있는 실행, 만료되거나 존재하지 않는 실행에는 동일한 LookupError를 반환한다. 키와 본문의 범위가 다르거나 스키마 버전이 다르면 ValueError로 중단한다. 조회 실패한 유형은 unknown으로 남기고 나머지 유형은 비교한다.

2026-12-16 모의 DynamoDB에서 정상·잔존·부분 실패 세 가지 CLI 결과와 대조했다. 아래 명령으로 비교 테스트만 실행할 수 있다.

```sh
uv run --locked python -m unittest discover -s tests -k test_compare_runs -v
```

## 개발과 운영 분리

[개발](../infra/dev/main.tf)과 [운영](../infra/prod/main.tf)은 공통 [모듈](../infra/modules/audit/main.tf)을 호출한다. 로컬 상태는 각 루트의 dev.tfstate와 prod.tfstate에 둔다. 함수, 역할, 정책, 로그 그룹, 테이블 이름에 각각 dev 또는 prod가 들어간다. 동일 계정 안에서 이름과 상태를 분리한 설계이며, 배포자 권한 분리와 원격 상태 잠금은 공동 배포 전 추가 검증이 필요하다.

실행 역할은 시드니 EC2 조회 5종, 해당 환경 테이블 PutItem, 해당 로그 그룹 스트림 생성과 기록을 허용한다. 조회용 Query와 GetItem은 점검 역할에 부여하지 않는다. 함수 ZIP은 패키지 초기화 코드와 audit.py, handler.py, history.py, api.py를 포함하고 [Python 런타임의 Boto3](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html)를 사용한다. 배포 시 런타임 SDK 호환성을 확인한다.

## 재현과 철거

저장소 루트에서 실행한다. init은 공급자를 내려받는다. 검사 스크립트는 임시 사본, 빈 상태, 가상 자격 증명을 사용한다. 실제 계정과의 차이 또는 IAM 허가 여부는 검증하지 않는다.

```sh
terraform fmt -check -recursive infra
terraform -chdir=infra/dev init -lockfile=readonly
terraform -chdir=infra/prod init -lockfile=readonly
python3 infra/check_plans.py
```

2026-12-17 빈 상태의 개발 계획 25개, 운영 계획 23개를 검사했다. ZIP 내부의 다섯 파일을 원본과 대조하고 개발 환경만 배포했다.

배포한 환경을 철거할 때는 먼저 계정과 리전, 해당 루트의 상태 목록을 대조한다. 필요한 보고서를 보존한 뒤 같은 Project 입력으로 해당 루트에서 `terraform plan -destroy`를 검토한다. 대상 외 리소스가 없고 데이터 삭제를 승인한 경우에만 저장한 철거 계획을 적용한다. 운영 테이블은 삭제 방지가 켜져 있어 철거 계획이 실패한다. 이력 보존 여부를 결정한 뒤 별도 변경으로 삭제 방지를 끄고 다시 계획한다. 이후 해당 환경의 상태 목록과 실제 함수·역할·정책·테이블·로그 그룹을 각각 확인한다. 기존 실습 리소스는 별도 수명 주기로 관리한다.
