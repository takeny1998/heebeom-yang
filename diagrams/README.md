# 공통 도식 디자인 시스템

`diagram.css`는 diagram-design의 밝은 팔레트 및 역할별 스타일을 바탕으로 구성하며 Tabler Icons의 원본 심볼을 재사용한다. 포트폴리오에서 정한 색상 구분, 글꼴 크기, 수동 행·열 배치 및 곡선 연결을 유지한다. 원본 diagram-design 전체 규격의 무변경 도입은 아니다.

- `contract.json`: 허용 유형·변형·테마·배치 규격. 새로운 종류가 필요하면 공통 계약을 확장한다.
- `definitions/*.json`: 각 도식의 노드·계층·관계·수동 행/열 배치 선언. 개별 CSS, 임의 클래스, 노드의 절대 좌표는 허용하지 않는다. `slot`은 열 정렬을 위한 명시적 공간, `stretch`는 의도된 확장 컨테이너이다. 경로의 상대 곡선 제어점은 수동 지정할 수 있다.
- `render.py`: HTML Flexbox로 실제 배치를 계산하고 공통 마크업으로 정적 SVG를 출력한다. 공통 CSS를 SVG에 삽입하여 `<img>`에서도 동작한다.
- `scripts/diagram_guard.py`: 생성기를 가져오지 않고 최종 SVG의 클래스, 표현 속성, 스타일 원본, 브라우저의 실제 경계와 접점 등을 확인한다. `layout-fit`은 네 방향 여백을 검사하고 `layout-stretch`는 최소 여백을 검사한다. 의도적인 넓은 구역은 명시적인 확장 유형을 선택하며 시각적 타당성은 수동 검토한다.
- `guard/legacy-diagrams.json`: 아직 이전하지 않은 기존 SVG 참조. 새 참조를 이 목록에 추가할 수 없으며 이전 완료 시 목록에서 제거한다.

## 실행

```sh
python diagrams/render.py
python diagrams/render.py --check
python scripts/diagram_guard.py
python scripts/diagram_guard.py --self-test
python scripts/diagram_guard.py --render --self-test
```

생성 및 렌더 검문에는 기존 CI의 Playwright/Chromium과 글꼴 환경을 이용한다. 일반 문안·도식 변경은 실제 생성 결과와 렌더만 검사하며, 검문기 또는 관련 공통 계약·생성기·CI 구성이 변경된 경우에만 고의 변형 테스트를 실행한다. 생성된 SVG의 직접 수정은 재생성 결과 불일치로 검출한다. 새 도식은 정의 파일을 추가하고 생성한 SVG를 HTML에서 참조한다. 현재 HTML에서 참조하는 SVG 도식 9개가 모두 공통 선언형 정의로 이전되었다. ERD, 물리적 저장 블록, 인덱스 범위 및 UML 컴포넌트 부분도 공통 계약으로 관리하며 레거시 목록은 비어 있다. 신규 도식에서는 CSS 배치 경계와 접점으로 자동 곡선 경로를 계산한다.

기계 검문은 도식의 기술적 의미, 아름다움, 최적의 공간 활용 또는 임의의 모든 결함의 검출을 보장하지 않는다. 연결선 내부 관통은 일정 간격 샘플로 검사하며 헤더를 가로지르는 관계선은 기존 마스킹 규칙을 유지한다. PDF의 최종 글리프 표시와 실제 인쇄 가독성은 기존 렌더 결과를 직접 검토한다.

참조: https://github.com/cathrynlavery/diagram-design/tree/main/skills/diagram-design/references, https://github.com/tabler/tabler-icons (MIT, icons/LICENSE).
