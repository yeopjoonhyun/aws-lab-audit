# 점검 한 번에 드는 비용

2026-12-14 시드니(ap-southeast-2) 기준 설계 추정치다. 30일 동안 같은 수의 점검을 실행하는 경우를 비교한다. 무료 제공량, 크레딧, 세금은 제외했다. 점검 대상인 기존 인프라의 사용료는 별도다.

| 방식 | 하루 1회 · 월 30회 | 하루 100회 · 월 3,000회 |
| --- | ---: | ---: |
| 기존 PC에서 CLI 실행 | $0 | $0 |
| 유료 Linux CI에서 점검당 1분 실행 | $0.18 | $18.00 |
| Lambda와 DynamoDB 및 로그 | $0.00078 | $0.07768 |

CLI는 기존 PC와 로컬 파일을 사용하므로 추가 컴퓨팅 비용을 0으로 가정했다. CI는 [GitHub Linux 2코어 x64 단가](https://docs.github.com/en/billing/reference/actions-runner-pricing) $0.006/분을 가정한 유료 시나리오다. 공개 저장소의 실제 청구액으로 해석하면 안 된다. CI 아티팩트 보관료는 제외했다.

요청형 구성은 짧은 실행 시간과 작은 보고서 덕분에 추정 비용이 낮다. 이력 탐색이 필요 없는 개인 실습은 CLI만으로 충분하다. 이력 공유가 필요하면 서버리스 구성을 선택하되 실제 실행 시간과 평균 항목 크기를 배포 후 측정한다.

## 계산 근거

월 실행 횟수를 N으로 둔다. 아래 단가는 AWS Price List의 시드니 첫 유료 구간이다. 저장량은 1 GiB를 1,048,576 KiB로 환산하며 30일 이력과 7일 로그가 계속 쌓이고 만료되는 정상 상태를 가정한다.

| 항목과 공식 단가표 | 월비용 계산식 (USD) | 월 3,000회 |
| --- | --- | ---: |
| [Lambda x86](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSLambda/current/ap-southeast-2/index.json) | N × (0.0000002 + 0.25 GB × 5초 × 0.0000166667) | 0.063100 |
| [DynamoDB Standard 온디맨드](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonDynamoDB/current/ap-southeast-2/index.json) | N × (4 WRU × 0.00000071 + 2 RRU × 0.0000001425) | 0.009375 |
| 테이블 저장 | N × 4 KiB ÷ 1,048,576 × 0.285 | 0.003262 |
| [CloudWatch Logs](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonCloudWatch/current/ap-southeast-2/index.json) | N × 1 KiB ÷ 1,048,576 × (0.67 + 0.033 × 7/30) | 0.001939 |

실행마다 4 KiB 항목 1건 저장, 4 KiB 이하 강한 일관성 읽기 2건, 로그 1 KiB를 가정한다. 읽기 단위는 비교용 예산이다. 목록 탐색, 별도 읽기 함수 호출, 재시도, TTL 삭제 지연, API, 인증, 웹 호스팅, 알림, 네트워크 비용은 포함하지 않았다. 브라우저 서비스 전체 견적은 배포 후 다시 계산한다. [철거 절차](history.md#재현과-철거)
