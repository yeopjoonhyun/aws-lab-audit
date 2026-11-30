# 실계정 검증 체크리스트

모의 테스트는 AWS 응답을 흉내 낸 것입니다. 이 문서는 실제 AWS 계정에서 리소스를 만들고 지운 뒤, `aws-lab-audit`가 그 변화를 정확히 보고하는지 한 번 확인하는 절차입니다.

- 리전: `ap-southeast-2`
- Project 태그: `aws-lab-audit-verify`
- 예상 비용: 1시간 안에 끝내면 1센트 미만 (1 GiB gp3 볼륨 2개, 연결하지 않은 Elastic IP 1개)
- 결과물: 계정 번호와 리소스 ID를 가린 보고서 3장과 비교 출력. `docs/evidence/`에 둡니다.

## 성공 기준

| # | 기준 | 확인 단계 |
| --- | --- | --- |
| 1 | 정리 전 `scan` 종료 코드 0. `account_id`가 `get-caller-identity` 결과와 같음. 리소스 3개, `review` 2개와 `retained` 1개 | 3 |
| 2 | 조회 권한 두 개만 있는 프로필로 1번이 성공함 | 1, 3 |
| 3 | 정리 후 `compare` 종료 코드 0. 삭제한 볼륨과 EIP는 "더 이상 조회되지 않음", Keep 볼륨은 "변경 없음", "새로 조회됨"은 없음 | 4 |
| 4 | 마지막 `scan`에서 두 유형 모두 "해당 Project 태그의 리소스 없음" | 5 |
| 5 | 가린 보고서 3장과 비교 출력이 `docs/evidence/`에 있고, 실제 계정 번호와 리소스 ID가 남아 있지 않음 | 6 |

## 준비

프로필 두 개를 씁니다.

| 프로필 | 용도 | 필요한 권한 |
| --- | --- | --- |
| `default` | 테스트 리소스 생성과 삭제 | 실습 계정의 기존 관리자 권한 |
| `lab-audit-readonly` | `aws-lab-audit scan` 실행 | IAM 역할 `aws-lab-audit-readonly`의 아래 정책만 |

`lab-audit-readonly`는 새 액세스 키 없이 `default` 사용자가 역할을 잠시 맡는 방식입니다. 역할의 신뢰 정책은 `default` 사용자 ARN 하나만 `sts:AssumeRole`을 허용하고, `~/.aws/config`에는 다음처럼 들어갑니다.

```ini
[profile lab-audit-readonly]
role_arn = arn:aws:iam::<ACCOUNT>:role/aws-lab-audit-readonly
source_profile = default
region = ap-southeast-2
```

역할에 붙인 인라인 정책입니다. `sts:GetCallerIdentity`는 별도 권한 없이 호출됩니다. Describe 작업은 리소스 단위 제한을 지원하지 않아서 `Resource`가 `*`입니다. `ec2:DescribeNatGateways`는 2026-11-29에 NAT 게이트웨이 점검을, `ec2:DescribeSnapshots`와 `ec2:DescribeImages`는 2026-11-30에 스냅샷 점검을 추가하면서 넣었습니다.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeVolumes", "ec2:DescribeAddresses", "ec2:DescribeNatGateways",
        "ec2:DescribeSnapshots", "ec2:DescribeImages"
      ],
      "Resource": "*"
    }
  ]
}
```

터미널에서 공통 값을 정합니다. 터미널을 닫으면 변수가 사라지므로 1단계부터 6단계까지는 한 창에서 진행합니다.

```sh
cd aws-lab-audit
export REGION=ap-southeast-2 PROJECT=aws-lab-audit-verify
export TAG="{Key=Project,Value=$PROJECT}"
mkdir -p reports docs/evidence
```

## 1. 읽기 전용 프로필 확인

- [ ] 실행

  ```sh
  aws sts get-caller-identity --profile lab-audit-readonly
  aws ec2 create-volume --dry-run --availability-zone ${REGION}a --size 1 \
    --region $REGION --profile lab-audit-readonly
  ```

- [ ] 첫 명령이 계정 번호를 출력합니다. `ACCOUNT=<출력된 Account 값>`으로 저장합니다.
- [ ] 두 번째 명령은 `UnauthorizedOperation`으로 실패해야 합니다. 생성 권한이 없다는 증거입니다.

## 2. 테스트 리소스 생성 (`default`)

- [ ] 실행

  ```sh
  VOL_REVIEW=$(aws ec2 create-volume --availability-zone ${REGION}a --size 1 --volume-type gp3 \
    --tag-specifications "ResourceType=volume,Tags=[$TAG]" \
    --region $REGION --profile default --query VolumeId --output text)

  VOL_KEEP=$(aws ec2 create-volume --availability-zone ${REGION}a --size 1 --volume-type gp3 \
    --tag-specifications "ResourceType=volume,Tags=[$TAG,{Key=Keep,Value=true}]" \
    --region $REGION --profile default --query VolumeId --output text)

  EIP=$(aws ec2 allocate-address --domain vpc \
    --tag-specifications "ResourceType=elastic-ip,Tags=[$TAG]" \
    --region $REGION --profile default --query AllocationId --output text)

  echo "$VOL_REVIEW $VOL_KEEP $EIP"
  ```

- [ ] ID 3개가 출력됩니다. 시작 시각을 적어 둡니다. 이때부터 비용이 발생합니다.
- [ ] 볼륨이 `available` 상태가 될 때까지 기다립니다.

  ```sh
  aws ec2 wait volume-available --volume-ids $VOL_REVIEW $VOL_KEEP \
    --region $REGION --profile default
  ```

## 3. 정리 전 조회 (`lab-audit-readonly`)

- [ ] 실행

  ```sh
  uv run aws-lab-audit scan --region $REGION --project $PROJECT \
    --profile lab-audit-readonly --output reports/before.json; echo "exit=$?"
  ```

- [ ] `exit=0`
- [ ] EBS: `$VOL_REVIEW`는 점검 대상, `$VOL_KEEP`는 유지 예외
- [ ] Elastic IP: `$EIP`는 점검 대상
- [ ] `reports/before.json`의 `account_id`가 `$ACCOUNT`와 같음
- [ ] 다른 도구로 대조합니다. AWS CLI 결과의 ID 집합이 보고서와 같아야 합니다.

  ```sh
  aws ec2 describe-volumes --filters Name=tag:Project,Values=$PROJECT \
    --region $REGION --profile lab-audit-readonly --query 'Volumes[].VolumeId'
  aws ec2 describe-addresses --filters Name=tag:Project,Values=$PROJECT \
    --region $REGION --profile lab-audit-readonly --query 'Addresses[].AllocationId'
  ```

## 4. 실습 정리 후 비교

- [ ] Keep이 없는 리소스만 삭제합니다 (`default`).

  ```sh
  aws ec2 delete-volume --volume-id $VOL_REVIEW --region $REGION --profile default
  aws ec2 release-address --allocation-id $EIP --region $REGION --profile default
  aws ec2 wait volume-deleted --volume-ids $VOL_REVIEW --region $REGION --profile default
  ```

- [ ] 다시 조회하고 비교합니다 (`lab-audit-readonly`).

  ```sh
  uv run aws-lab-audit scan --region $REGION --project $PROJECT \
    --profile lab-audit-readonly --output reports/after.json; echo "exit=$?"
  uv run aws-lab-audit compare reports/before.json reports/after.json \
    > reports/compare.txt; echo "exit=$?"; cat reports/compare.txt
  ```

- [ ] 두 명령 모두 `exit=0`
- [ ] "이 태그 범위에서 더 이상 조회되지 않음"에 `$VOL_REVIEW`와 `$EIP`
- [ ] "변경 없음"에 `$VOL_KEEP`
- [ ] "새로 조회됨" 줄이 없음

## 5. 전체 정리와 마지막 조회

- [ ] Keep 볼륨까지 삭제합니다.

  ```sh
  aws ec2 delete-volume --volume-id $VOL_KEEP --region $REGION --profile default
  aws ec2 wait volume-deleted --volume-ids $VOL_KEEP --region $REGION --profile default
  uv run aws-lab-audit scan --region $REGION --project $PROJECT \
    --profile lab-audit-readonly --output reports/final.json; echo "exit=$?"
  ```

- [ ] `exit=0`, EBS와 Elastic IP 모두 "해당 Project 태그의 리소스 없음"
- [ ] 종료 시각을 적습니다. 이 시점 이후로는 비용이 발생하지 않습니다.

## 6. 증거 정리

`reports/`는 Git에서 제외되어 있습니다. 공개용 사본만 가려서 `docs/evidence/`로 복사합니다.

- [ ] 실행

  ```sh
  for f in before.json after.json final.json compare.txt; do
    sed -e "s/$ACCOUNT/123456789012/g" \
        -e "s/$VOL_REVIEW/vol-review-masked/g" \
        -e "s/$VOL_KEEP/vol-keep-masked/g" \
        -e "s/$EIP/eipalloc-review-masked/g" \
        reports/$f > docs/evidence/$f
  done
  grep -rE "$ACCOUNT|$VOL_REVIEW|$VOL_KEEP|$EIP" docs/evidence && echo "가리지 못한 값 있음" || echo "가림 확인"
  ```

- [ ] `가림 확인`이 출력됩니다.
- [ ] `uv run aws-lab-audit compare docs/evidence/before.json docs/evidence/after.json`이 가린 파일로도 같은 결과를 냅니다.
- [ ] 아래 기록을 채웁니다.

## 실행 기록

| 항목 | 값 |
| --- | --- |
| 실행 날짜 | 2026-11-28 |
| 시작 시각 / 종료 시각 | 09:58:59 UTC / 10:00:00 UTC (리소스 유지 약 1분) |
| 성공 기준 1–5 | 모두 충족. 증거는 [`docs/evidence/`](evidence/) |
| 예상과 다르게 나온 점 | 도구 동작은 예상과 같았음. 실행 중 출력을 `sed`로 넘긴 명령은 종료 코드가 `sed` 것으로 바뀌어, 파이프 없이 다시 확인함 |

## NAT 게이트웨이 검증 (보고서 버전 2)

NAT 게이트웨이는 시간당 요금이 EBS나 Elastic IP보다 커서 따로 짧게 검증합니다. Elastic IP와 인터넷 게이트웨이가 필요 없는 private NAT를 기본 VPC 서브넷에 만듭니다. 시간당 요금은 public NAT와 같습니다.

### 성공 기준

| # | 기준 |
| --- | --- |
| N1 | 정리 전 `scan` 종료 코드 0, 보고서 버전 2, NAT가 "점검 대상" |
| N2 | 삭제 요청 직후 `scan`에서 NAT가 `deleting`으로 "상태 확인 필요" |
| N3 | 삭제 완료 뒤 AWS 직접 조회는 `deleted`를 돌려주지만, `scan`에는 NAT가 없음 |
| N4 | `compare` 종료 코드 0, NAT는 "더 이상 조회되지 않음" |
| N5 | NAT용 네트워크 인터페이스와 결제 상태의 NAT가 0개 |

### 절차

```sh
mkdir -p reports/nat
SUBNET=$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true \
  --region $REGION --profile default --query 'sort_by(Subnets,&AvailabilityZone)[0].SubnetId' --output text)

NAT=$(aws ec2 create-nat-gateway --connectivity-type private --subnet-id $SUBNET \
  --tag-specifications "ResourceType=natgateway,Tags=[$TAG]" \
  --region $REGION --profile default --query NatGateway.NatGatewayId --output text)
aws ec2 wait nat-gateway-available --nat-gateway-ids $NAT --region $REGION --profile default

uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/nat/before.json; echo "exit=$?"

aws ec2 delete-nat-gateway --nat-gateway-id $NAT --region $REGION --profile default
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/nat/during.json; echo "exit=$?"
aws ec2 wait nat-gateway-deleted --nat-gateway-ids $NAT --region $REGION --profile default

aws ec2 describe-nat-gateways --nat-gateway-ids $NAT \
  --region $REGION --profile lab-audit-readonly --query 'NatGateways[].State' --output text
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/nat/after.json; echo "exit=$?"
uv run aws-lab-audit compare reports/nat/before.json reports/nat/after.json \
  > reports/nat/compare.txt; echo "exit=$?"; cat reports/nat/compare.txt

aws ec2 describe-network-interfaces \
  --filters Name=description,Values="Interface for NAT Gateway $NAT" \
  --region $REGION --profile default --query 'length(NetworkInterfaces)' --output text
```

가린 사본은 6단계와 같은 방식으로 `docs/evidence/nat/`에 만듭니다. 계정 번호, NAT ID, 서브넷 ID를 바꿉니다.

### 실행 기록

| 항목 | 값 |
| --- | --- |
| 실행 날짜 | 2026-11-29 |
| 생성 / 삭제 완료 | 07:45:16 UTC / 07:48:54 UTC (약 4분) |
| 성공 기준 N1–N5 | 모두 충족. 증거는 [`docs/evidence/nat/`](evidence/nat/) |
| 예상과 다르게 나온 점 | 없음. 삭제 요청 직후 조회에서 `deleting` 상태를 실제로 확인함 |

## EBS 스냅샷 검증 (보고서 버전 3)

AMI가 쓰는 스냅샷이 "연결됨"으로 구분되고, AMI를 해제하면 "점검 대상"으로 바뀌는지 확인합니다. 1 GiB 볼륨은 스냅샷을 만든 직후 지우고, AMI는 부팅용이 아니라 스냅샷 연결을 만들기 위해서만 등록합니다. AMI 등록 자체는 요금이 없습니다.

### 성공 기준

| # | 기준 |
| --- | --- |
| S1 | 정리 전 `scan` 종료 코드 0, 보고서 버전 3. AMI가 쓰지 않는 스냅샷은 "점검 대상", AMI가 쓰는 스냅샷은 AMI ID와 함께 "연결됨" |
| S2 | AMI가 쓰는 스냅샷을 지우려 하면 AWS가 `InvalidSnapshot.InUse`로 거부 |
| S3 | 쓰지 않는 스냅샷을 지운 뒤 `compare`: 지운 것은 "더 이상 조회되지 않음", AMI가 쓰는 것은 "변경 없음" |
| S4 | AMI를 등록 해제한 뒤 `compare`: 같은 스냅샷이 "연결됨"에서 "점검 대상"으로 변경 |
| S5 | 마지막 `scan`에서 네 유형 모두 리소스 없음. 스냅샷, AMI, 볼륨 직접 조회도 0개 |

### 절차

같은 볼륨에서 스냅샷을 연달아 만들면 `SnapshotCreationPerVolumeRateExceeded`로 거부될 수 있습니다. 두 번째 스냅샷은 첫 스냅샷을 복사해 만듭니다. 각 명령이 실패하면 다음 단계로 넘어가지 말고 멈춥니다.

```sh
mkdir -p reports/snapshot
VOL=$(aws ec2 create-volume --availability-zone ${REGION}a --size 1 --volume-type gp3 \
  --tag-specifications "ResourceType=volume,Tags=[$TAG]" \
  --region $REGION --profile default --query VolumeId --output text)
aws ec2 wait volume-available --volume-ids $VOL --region $REGION --profile default

SNAP_REVIEW=$(aws ec2 create-snapshot --volume-id $VOL \
  --tag-specifications "ResourceType=snapshot,Tags=[$TAG]" \
  --region $REGION --profile default --query SnapshotId --output text)
aws ec2 wait snapshot-completed --snapshot-ids $SNAP_REVIEW --region $REGION --profile default
aws ec2 delete-volume --volume-id $VOL --region $REGION --profile default

SNAP_AMI=$(aws ec2 copy-snapshot --source-region $REGION --source-snapshot-id $SNAP_REVIEW \
  --tag-specifications "ResourceType=snapshot,Tags=[$TAG]" \
  --region $REGION --profile default --query SnapshotId --output text)
aws ec2 wait snapshot-completed --snapshot-ids $SNAP_AMI --region $REGION --profile default

AMI=$(aws ec2 register-image --name "aws-lab-audit-verify-$(date -u +%Y%m%d%H%M%S)" \
  --architecture x86_64 --root-device-name /dev/xvda --virtualization-type hvm \
  --block-device-mappings "DeviceName=/dev/xvda,Ebs={SnapshotId=$SNAP_AMI,VolumeType=gp3}" \
  --tag-specifications "ResourceType=image,Tags=[$TAG]" \
  --region $REGION --profile default --query ImageId --output text)
aws ec2 wait image-available --image-ids $AMI --region $REGION --profile default

uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/snapshot/before.json; echo "exit=$?"

aws ec2 delete-snapshot --snapshot-id $SNAP_REVIEW --region $REGION --profile default
aws ec2 delete-snapshot --snapshot-id $SNAP_AMI --region $REGION --profile default  # 거부돼야 함
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/snapshot/after.json; echo "exit=$?"
uv run aws-lab-audit compare reports/snapshot/before.json reports/snapshot/after.json

aws ec2 deregister-image --image-id $AMI --region $REGION --profile default
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/snapshot/deregistered.json; echo "exit=$?"
uv run aws-lab-audit compare reports/snapshot/after.json reports/snapshot/deregistered.json

aws ec2 delete-snapshot --snapshot-id $SNAP_AMI --region $REGION --profile default
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/snapshot/final.json; echo "exit=$?"
```

가린 사본은 6단계와 같은 방식으로 `docs/evidence/snapshot/`에 만듭니다. 계정 번호, 볼륨·스냅샷·AMI ID를 바꿉니다.

### 실행 기록

| 항목 | 값 |
| --- | --- |
| 실행 날짜 | 2026-11-30 |
| 시작 / 마지막 삭제 | 01:40:08 UTC / 01:43:52 UTC (약 4분) |
| 성공 기준 S1–S5 | 모두 충족. 증거는 [`docs/evidence/snapshot/`](evidence/snapshot/) |
| 예상과 다르게 나온 점 | 같은 볼륨에서 스냅샷 두 개를 연달아 요청하자 두 번째가 `SnapshotCreationPerVolumeRateExceeded`로 거부됨. 첫 스크립트가 오류에도 멈추지 않아 볼륨까지 지운 뒤였으므로, 남은 스냅샷을 복사해 두 번째 스냅샷을 만들었음. 위 절차는 처음부터 복사를 쓰도록 고침 |

## 중간에 멈췄을 때

남은 리소스가 있는지 확인하고 지웁니다. 이 문서에서 만든 리소스에는 모두 Project 태그가 있습니다.

```sh
uv run aws-lab-audit scan --region $REGION --project $PROJECT \
  --profile lab-audit-readonly --output reports/recovery-$(date +%H%M%S).json
```

보고서에 나온 볼륨은 `aws ec2 delete-volume`, Elastic IP는 `aws ec2 release-address`, NAT 게이트웨이는 `aws ec2 delete-nat-gateway`로 삭제합니다. 스냅샷이 AMI에 연결돼 있으면 `aws ec2 deregister-image`로 AMI를 먼저 해제한 뒤 `aws ec2 delete-snapshot`으로 삭제합니다.
