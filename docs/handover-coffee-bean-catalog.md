# Handover: coffee bean catalog project

이 문서는 `dc_profiler`에서 분리할 별도 프로젝트 `coffee_bean_catalog`에 넘길 요구사항과 초기 설계를 기록한다.

## 분리 이유

`dc_profiler`는 디시인사이드 커피 갤러리 글/댓글을 수집하고 분석하는 도구로 유지한다.

로스터리 사이트에서 원두 상품 정보를 수집하는 기능은 다음 이유로 별도 프로젝트가 적합하다.

- 사이트별 HTML/JS/상품 API 구조가 자주 바뀔 수 있다.
- 브라우저 렌더링, 쇼핑몰 파서, 요청 지연, 품절 추적 등 의존성이 다르다.
- 수집된 원두 DB는 `dc_profiler` 외에도 다른 도구에서 재사용할 수 있다.
- `dc_profiler`는 외부 DB/export를 읽기 전용으로 참조하면 충분하다.

## 새 프로젝트 책임

프로젝트명 제안: `coffee_bean_catalog`

책임:

- 로스터리 seed 관리
- 로스터리 사이트별 원두 상품 수집
- 원두명, 산지, 지역, 농장, 생산자, 품종, 프로세스, 테이스팅 노트, 가격, 용량, 품절 상태 저장
- 상품 정보 스냅샷 보관
- SQLite DB와 JSONL/CSV export 제공

비책임:

- DC 글/댓글 수집
- 커뮤니티 글 정보성 점수화
- 고닉 랭킹
- DC 은어 후보 리뷰

## 초기 seed

사용자가 많이 이용한다고 제공한 로스터리:

```csv
roastery_id,name,kind,aliases,website_url,shop_url,links_url,dc_nicknames,notes
mungstery,믕스터리,roastery,믕|mungstery|Mungstery,https://mungstery.com/,https://mungmung.site/,https://litt.ly/mungstery,,믕스터리는 음료수의 '음'을 뒤집은 '믕'과 로스터리를 합한 이름
```

관련 용어:

- `믕스터리`: 음료수의 `음`을 뒤집은 `믕` + 로스터리
- `믕`: 커뮤니티식 표현. 커피/음료 맥락에서 등장 가능

## 권장 DB 스키마

### roasteries

- `roastery_id`
- `name`
- `kind`
- `aliases`
- `website_url`
- `shop_url`
- `links_url`
- `dc_nicknames`
- `notes`

### beans

- `bean_id`
- `roastery_id`
- `name`
- `origin_country`
- `origin_region`
- `farm`
- `producer`
- `variety`
- `process`
- `roast_level`
- `tasting_notes`
- `price`
- `weight`
- `product_url`
- `first_seen_at`
- `last_seen_at`
- `status`

### bean_snapshots

- `snapshot_id`
- `bean_id`
- `roastery_id`
- `captured_at`
- `raw_title`
- `raw_description`
- `price`
- `availability`
- `product_url`
- `raw_json`

## 권장 CLI

```powershell
python -m catalog.cli init-db --db data/beans.db
python -m catalog.cli import-roasteries knowledge/roasteries.csv --db data/beans.db
python -m catalog.cli crawl --roastery mungstery --db data/beans.db
python -m catalog.cli export --db data/beans.db --format jsonl --output export/beans.jsonl
```

## `dc_profiler`와 연결 방식

`coffee_bean_catalog`는 다음 중 하나를 제공한다.

- SQLite: `data/beans.db`
- JSONL: `export/beans.jsonl`
- CSV: `export/beans.csv`, `export/roasteries.csv`

`dc_profiler`는 이를 읽기 전용으로 참조해 글/댓글 분석 시 다음을 보강한다.

- 로스터리명/별칭 매칭
- 현재 판매 중인 원두명 매칭
- 산지/생산자/품종/프로세스명 식별
- 커뮤니티 글의 원두 소식/후기/잡담 구분 개선

## 첫 구현 순서

1. 새 repo 생성
2. SQLite schema 작성
3. `knowledge/roasteries.csv` seed 작성
4. `mungstery` adapter 골격 작성
5. `mungmung.site`, `mungstery.com`, `litt.ly/mungstery` 구조 조사
6. 상품 URL/상품명/가격/품절 여부부터 저장
7. 상세 필드 추출은 이후 점진적으로 확장

## 사이트 조사 메모

초기 확인:

- `https://mungmung.site/`: 일반 fetch에서 403이 보일 수 있음
- `https://mungstery.com/`: HTML 응답은 있으나 추출 가능한 내용이 제한적일 수 있음
- `https://litt.ly/mungstery`: JavaScript 앱. 브라우저 렌더링이 필요할 수 있음

따라서 첫 adapter는 다음 순서로 조사한다.

1. 브라우저 렌더링으로 실제 링크/상품 페이지 확인
2. 네트워크 요청에서 상품 API 여부 확인
3. API가 있으면 API 기반 수집
4. API가 없으면 Playwright/브라우저 렌더링 기반 수집

## 현재 `dc_profiler`에 남길 것

- `knowledge/seed_terms.csv`에는 `믕`, `믕스터리` 같은 분석용 배경지식은 유지 가능
- 원두 상품 DB 생성/수집 코드는 두지 않음
- 나중에 외부 catalog DB를 읽는 import/reference 기능만 추가
