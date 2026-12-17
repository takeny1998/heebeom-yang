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
