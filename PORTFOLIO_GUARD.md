# 포트폴리오 검문 Gate V3

검문은 의미 계약과 기계 Gate를 분리한다.

- 의미 계약: 페이지가 무엇을 설명해야 하는지는 metadata에 선언하고 CI는 이를 의미적으로 판정하지 않는다.
- 기계 Gate: 1~9쪽 heading, asset, SVG 형식, 필수 SVG label, 페이지 전용 CSS 신규 추가, 4쪽 구조 불변식, commit contract를 검사한다.
- 독립 실행: claims, self-test, render job은 서로 독립적으로 끝까지 실행하고 마지막 final-gate에서 결과를 집계한다.
- 렌더 비교: 1~9쪽 전체를 동일 Chromium 조건에서 before/after로 렌더하고, 계약에 허용된 페이지만 시각적으로 달라질 수 있다.
- merge commit은 contract footer 대상에서 제외하고 실제 변경 커밋의 footer를 검문한다.

현재 기존 페이지 전용 CSS selector는 baseline 부채로 동결한다. 신규 추가는 실패하며, 별도 정리 리비전에서 단계적으로 0으로 줄인다.

## V38 최종 Gate

- 페이지 ID 기반 CSS selector baseline: 0
- 6·7쪽 Activity Diagram: UML 타입 수와 모든 선언 edge의 source/target 검증
- 8쪽 Component Diagram: Component 6개, InformationFlow 13개, 각 flow source/target 및 의미 검증
- 9쪽 모듈 도식: data-edge/data-kind/data-node 계약 검증
- FINAL-V38-001: visualPolicy=none으로 기존 main 대비 렌더 픽셀 변화가 있으면 실패
- 렌더 job이 최종 A4 PDF(final-portfolio.pdf)를 함께 생성

## V39 의미 연속성 Gate

- 소재 범위는 기존 9쪽의 OMS와 SRS 사례를 유지한다. SMD와 OMS Excel 메모리 사례는 신규 소재로 추가하지 않고 제외 사유를 원장에 기록한다.
- 1~9쪽마다 contentContract를 두고 소개 페이지는 context, 기술 사례는 problem/decision/result 역할과 핵심 문구를 검증한다.
- 2쪽은 수동 연동 요구 -> 특주 옵션 업무 확인 -> 원본/업무 분류 생명주기 분리 -> 운영자 관리 성과를 보존한다.
- 4쪽은 새벽 물류 업무 -> MHA 승격 후 접속 실패 -> ARP VIP 실패 -> Overlay VIP/Route Table -> Redis Sentinel/Spring Session -> Blue-Green 48시간 복귀 -> 업무 중단 0건을 보존한다.
- 6~8쪽은 초기 수익 기회 누락/실패 전파, 최신성·피봇, 회원별 TX 격리의 문제·판단·결과를 각각 보존한다.
- 9쪽은 전체 헥사고날 구조가 아니라 메시지 소비 경계에서 ArticleRepositoryImpl.findAllBoundChunk()까지의 병목 조사 경로를 보존한다. trace edge는 조사 순서이며 직접 호출 관계를 뜻하지 않는다.
- CONTENT-V39-001은 시각 변경을 2·4·6·7·9쪽으로만 허용한다.

## PR Gate 범위 축소

PR Gate는 검증 가능한 항목만 유지한다.

- 검증: HTML heading/asset 참조, 자산 파일 존재, 페이지별 contentContract, commit contract, 페이지 수, 깨진 이미지, overflow, 허용된 변경 페이지, before/after 렌더 비교
- 제외: SVG 내부 XML 구조, UML 타입 수, edge source/target, SVG 텍스트, 구조 digest, 아이콘 수, viewBox 해시 검증
- SVG 내부 의미와 연결 관계는 CI 통과 조건으로 사용하지 않고 실제 렌더 및 설계 검토에서 판정한다.

## 공통 도식 디자인 계약

- 도식의 기술적 의미 및 유형별 노드 개수는 기존과 같이 수동 검토한다. 공통 디자인 시스템을 사용하는 SVG에 한해 클래스·표현 속성·공통 CSS 원본·생성 산출물과 실제 렌더 경계를 기계적으로 검문한다.
- `diagrams/definitions/`는 수동 행·열 구성만 선언하고 CSS Flexbox로 배치한다. 개별 스타일 및 노드 절대 좌표는 정의에서 허용하지 않는다.
- `scripts/diagram_guard.py`는 생성기와 독립적으로 최종 SVG를 검문한다. 정상 산출물과 고의 변형에 대한 검문은 동일한 코드로 실행한다.
- `guard/legacy-diagrams.json`의 기존 7개 도식은 순차 이전 대상으로 관리한다. 신규 SVG 참조를 이 목록에 추가해 디자인 계약을 우회할 수 없다.
- 기존 claims, self-test, render 및 final-gate에 공통 도식 검문을 통합하며 `diagrams/**` 변경도 CI 실행 조건에 포함한다. 세부 적용 범위와 실행법은 `diagrams/README.md`를 따른다.


## 문서 라이브러리 전용 검증 브랜치

문서 전용 `style.css` 및 페이지 선택자 원장을 제거하고 Pico CSS Classless 2.1.1과 Paper CSS 0.4.1 원본만 참조한다. 라이브러리 원본은 MIT 라이선스와 함께 보존한다. `document_guard.py`는 승인된 CSS 원본 Git Blob 해시, 스타일시트 목록, HTML 클래스와 속성 허용 목록을 검사한다. 기존 문서 콘텐츠와 도식 계약은 유지한다. 기존 27/16/12/11/10/9pt 자체 토큰은 라이브러리 기본값으로 대체되며, 9쪽 인쇄가 넘치면 실패한다. CSS 재정의로 실패를 숨기지 않는다.
