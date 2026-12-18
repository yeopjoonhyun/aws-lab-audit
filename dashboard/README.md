# 점검 이력 비교 데모

저장소 루트에서 다음 명령을 실행한 뒤 생성된 `dist/demo/index.html`을 브라우저로 연다. CSS, JavaScript와 가상 보고서가 HTML 한 파일에 들어 있어 AWS 로그인이나 로컬 서버가 필요 없다.

```sh
uv run --locked python dashboard/build.py
```

![조회 실패와 잔존을 함께 보여 주는 점검 이력 비교 화면](../docs/demo.png)

## 시연 순서

1. 기본 선택인 16시와 16시 10분을 비교한다. EBS 볼륨 한 건은 여전히 점검 대상이다. Elastic IP 행을 열어 조회 실패 원인을 확인한다.
2. 16시 10분을 해제하고 16시 15분을 선택한다. 네 건이 범위에서 사라졌다. Project 태그가 변경돼도 같은 결과가 나타날 수 있다.
3. 16시 15분을 해제하고 16시 5분을 선택한다. 두 실행 사이에 변화가 없어도 점검 대상은 네 건 남아 있다.

## 데이터와 검증 범위

빌드는 examples의 before, partial, after 보고서만 읽는다. 재점검은 before를 재사용하고 시각은 데모용으로 재구성했다. 여섯 가지 조합의 결과는 기존 Python compare로 미리 계산한다. 필터 개수는 화면의 행 수다. 조회 실패는 유형 전체를 한 행으로 표시한다. 새로 조회되거나 판정이 바뀌는 입력은 지원 범위를 벗어나므로 빌드를 중단한다.

실제 AWS 보고서와 운영자 로그인은 연결하지 않았다. 배포 시 dist/demo의 생성물만 사용한다. 브라우저 검증에는 Node.js와 Google Chrome을 사용한다.

```sh
npm ci --prefix dashboard --ignore-scripts
node dashboard/check.cjs
```

2026-12-18 Chrome에서 네 가지 너비로 여섯 조합을 확인했다. 결과 행 수, 선택 해제, 필터 빈 상태, 상세 근거, 수평 넘침과 외부 요청도 검사했다. 스크린샷은 Git에서 제외한 reports/dashboard에 보관한다.
