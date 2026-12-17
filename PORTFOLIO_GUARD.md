# 포트폴리오 검문 Gate V2

검문을 두 층으로 분리한다.

1. 기계 Gate: HTML/CSS/SVG 구조, 변경 파일 범위, style-only 구조 동일성, 렌더 overflow/깨진 이미지/페이지 수를 CI가 판정한다.
2. 의미 계약: H2/H3 역할과 페이지 목적은 guard/portfolio-claims.json에 선언한다. CI는 의미를 임의 해석하지 않고 선언과 실제 diff가 충돌하지 않는지를 검증한다.

모든 변경 커밋은 Portfolio-Contract footer를 정확히 하나 가진다.

현재 page-specific CSS 80개는 기존 부채 baseline으로 동결한다. 새 selector 추가는 실패시키고, 별도 정리 변경에서 80→0으로 줄인다.

P04-STYLE-001은 4쪽 H2/H3와 본문을 유지하고 기존 AWS SVG의 노드, 아이콘, 연결선, 좌표, viewBox를 보존한 채 스타일 속성만 변경하는 계약이다.
