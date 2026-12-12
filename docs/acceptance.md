# 정리 후 점검 결과를 어떻게 판단할까?

실습 운영자는 정리 후에도 확인해야 할 리소스와 권한 문제로 확인하지 못한 리소스를 구분해야 한다. 두 문제가 동시에 발생하면 **조회 실패를 먼저 알리고, 확인된 점검 대상도 함께 보여 준다.** 이 기준은 현재 CLI에 적용하며 이후 Lambda와 웹 화면에서도 같은 입력으로 검증한다.

## 인수 조건

이전 보고서는 [before.json](../examples/before.json)으로 고정한다. 계정, 리전, Project 태그 값과 보고서 버전은 양쪽이 같아야 한다. 아래 종료 코드는 `compare --json --fail-on-review` 기준이다.

| 이후 보고서 | 기대 결과 | 운영자가 할 일 |
| --- | --- | --- |
| [after.json](../examples/after.json) | `0` · 모든 유형을 비교했고 이후 점검 대상은 0건이다. 유지 예외 볼륨과 AMI가 사용하는 스냅샷은 남아 있다. | 범위에서 사라진 항목을 확인한다. 태그가 바뀌어도 목록에서 사라질 수 있다. |
| [before.json](../examples/before.json) 재사용 | `3` · 변화가 없어도 EBS, Elastic IP, NAT 게이트웨이, 스냅샷에 점검 대상이 하나씩 남는다. | 각 항목의 판정 근거와 사용 목적을 확인한다. |
| [partial.json](../examples/partial.json) | `2` · Elastic IP는 비교 불가다. EBS 점검 대상과 NAT 게이트웨이의 변화는 계속 표시한다. | 확인된 볼륨을 검토하고 Elastic IP 조회 권한을 확인한 뒤 다시 점검한다. |

입력 형식이나 범위가 잘못되면 종료 코드 `1`과 오류 메시지를 반환하고 비교 JSON은 출력하지 않는다. `--fail-on-review`를 생략하면 점검 대상만 남은 경우에도 코드가 `0`이므로 자동 판정에는 이 옵션을 사용한다.

## AWS 계정 없이 재현하기

저장소 루트에서 아래 명령을 실행한다. 각 비교 직후에 종료 코드를 출력한다.

```sh
for report in after before partial; do
  code=0
  uv run --locked aws-lab-audit compare --json --fail-on-review \
    examples/before.json "examples/$report.json" || code=$?
  printf '%s → %s\n' "$report" "$code"
done
```

부분 실패 사례는 [자동 테스트](../tests/test_audit.py)의 `test_partial_lookup_preserves_review_and_completed_comparisons`에서 다음 세 가지를 함께 검사한다.

- `changes.eip`에는 이전 조회 성공과 이후 `AccessDenied`가 기록된다. 조회하지 못한 IP를 사라진 항목으로 집계하지 않는다.
- `changes.ebs.unchanged`에 `vol-demo-unused`가 `review`로 남는다.
- `changes.nat.no_longer_visible`에 `nat-demo-unused`가 포함된다.
