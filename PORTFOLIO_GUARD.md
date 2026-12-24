# 포트폴리오 검증

CI는 문서와 도식의 실제 출력 결함 및 공통 디자인 규칙만 검사한다. 문안과 제목, 페이지별 이미지 구성, 기술 설명의 의미는 작성 및 리뷰 과정에서 확인한다.

## 공통 제목 계층

- Display(32pt): 이력서의 이름, 포트폴리오의 프로젝트명. 포트폴리오의 프로젝트명은 `p.display`로 표시하고 접근성 제목 역할을 유지한다.
- H1(22pt): 이력서 최상위 분류. 포트폴리오에서는 사용하지 않는다.
- H2(18pt): 이력서 개별 프로젝트 및 교육·자격 분류.
- H3(14pt): 개별 경험 및 포트폴리오의 상세 사례·프로젝트 소개 하위 제목.
- H4(12pt), H5(11pt): 경험 하위 절 및 세부 구현 사항.
- 본문(10pt), 캡션 및 기술 스택 칩(9pt), 코드(8pt)는 유지한다.

## 필수 검증

- 문서: `index.html` 1~9쪽 번호 및 `resume.html` 원본 연속 문서(강제 페이지 번호 없음), 브라우저에서 A4 단위 자동 배치, 공통 `style.css` 연결, 인라인 스타일 금지, 페이지 전용 CSS 신규 추가 금지, 공통 글꼴 크기 규칙.
- 도식: 선언형 정의와 생성 SVG 일치, 공통 스타일 및 형식, 실제 브라우저의 노드 중첩·연결선 관통·접점·텍스트 및 경계 검문.
- 출력: 포트폴리오의 HTML 및 PDF 9쪽, 이력서 PDF의 빈 페이지, 이미지 로딩, 영역 초과를 검문한다. 이력서는 페이지 수를 제한하지 않는다. 브라우저에서 글꼴 로딩 후 A4 본문 영역에 제목과 후속 항목을 순서대로 배치하고, 다음 블록이 남은 공간을 초과할 때만 새 페이지를 생성한다. 실제 PDF와 화면의 페이지 수 및 개별 블록의 페이지 배치가 같은지, 영역 초과와 빈 페이지가 없는지 검문한다. 이력서 페이지 이미지는 실제 PDF를 Poppler로 렌더링한다. 이력서 출력은 `artifacts/compare/resume/screen-*.png`, `artifacts/compare/resume/page-*.png` 및 `artifacts/compare/final-resume.pdf`로 제공한다.

모든 검증은 하나의 GitHub Actions 작업에서 수행한다. 검문기나 관련 디자인 계약, 생성기 또는 CI 구성이 변경된 경우에만 고의 변형 테스트를 추가 수행한다. 정상 문안이나 도식 정의 수정에 대한 고의 변형 테스트는 반복하지 않는다.

## 전후 비교

이력서는 현재 출력만 검문하고 별도 과거 문서 생성이나 픽셀 차이 계약을 요구하지 않는다. 포트폴리오의 기존 페이지별 전후 비교 이미지와 픽셀 차이 보고서는 검토 자료로 제공한다. 시각 변경의 발생 여부 및 변경 페이지는 실패 조건이 아니다. 비교 기준 문서의 페이지 수·이미지 로딩·영역 초과는 보고서에 남기되 현재 문서의 통과 조건으로 사용하지 않는다.

## 폐지된 계약

페이지별 필수 문구·제목·이미지 목록, 커밋별 허용 파일·허용 페이지 및 `Portfolio-Contract` 꼬리말 의무를 폐지한다. 이전 의미 원장과 계약 이력은 Git 이력의 `guard/portfolio-claims.json`에서 확인할 수 있으며 신규 변경 시 갱신하지 않는다. 공통 글꼴과 페이지 전용 CSS 제한만 `guard/portfolio-design.json`으로 분리했다.

## 실행

```sh
python scripts/portfolio_guard.py --root .
python diagrams/render.py --check
python scripts/diagram_guard.py --render
python scripts/render_compare.py --root . --base-sha <비교-커밋>
```

검문기 자체를 변경한 경우:

```sh
python scripts/portfolio_guard.py --root . --self-test
python scripts/diagram_guard.py --render --self-test
```

도식 관련 상세 계약은 `diagrams/README.md`를 따른다. CI 통과는 문안의 사실성이나 도식의 업무 의미, 최적 배치를 보증하지 않는다.
