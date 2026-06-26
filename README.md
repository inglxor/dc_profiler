# dc_profiler

디시인사이드 커피 마이너 갤러리의 최근 글과 댓글을 수집하고, 커피 정보성이 높은 글을 찾아내기 위한 실험용 프로토타입입니다.

현재 목표는 완성된 검색/알림 서비스가 아니라, 다음 가설을 빠르게 검증하는 것입니다.

1. 최근 글을 안정적으로 수집할 수 있는가?
2. 은어·약어·변형어를 표준 개념으로 묶을 수 있는가?
3. 욕설, 앱 서명, 반복 문구 같은 노이즈를 줄일 수 있는가?
4. 제목·본문·댓글 신호만으로 정보성 글을 어느 정도 선별할 수 있는가?
5. 고닉/고정닉 작성자의 분야별 정보 기여도를 근거와 함께 누적할 수 있는가?

## 빠른 실행

```powershell
python -m pip install -r requirements.txt
python -m dc_profiler.cli collect --pages 1 --output data/recent.jsonl
python -m dc_profiler.cli analyze data/recent.jsonl
```

`collect`는 공개 목록과 본문을 낮은 요청 빈도로 읽습니다. 사이트에 부담을 주지 않도록 기본 지연 시간이 설정되어 있습니다.

## 최근 1주 실험 흐름

하루 글이 많으므로, 먼저 목록 메타데이터를 넓게 모은 뒤 가능성이 높은 글부터 본문을 채우는 방식이 기본입니다.

```powershell
python -m dc_profiler.cli collect --days 7 --metadata-only --output data/week.jsonl
python -m dc_profiler.cli hydrate data/week.jsonl --limit 300
python -m dc_profiler.cli analyze data/week.jsonl
python -m dc_profiler.cli review data/week.jsonl --output data/week-review.csv
python -m dc_profiler.cli review data/week.jsonl --sample-size 120 --output data/week-review-sample.csv
```

CSV의 `label` 열에 `useful`, `noise`, `unsure` 중 하나를 입력하면 필터 성능을 평가할 수 있습니다.

```powershell
python -m dc_profiler.cli evaluate data/week-review-sample.csv --threshold 30
```

## 댓글 포함 수집

댓글에도 레시피 보정, 장비 비교, 원두 후기 보충 같은 정보가 자주 있으므로 `hydrate` 단계에서 댓글을 함께 가져올 수 있습니다.

```powershell
python -m dc_profiler.cli hydrate data/week.jsonl --limit 300 --comments
python -m dc_profiler.cli review data/week.jsonl --sample-size 120 --output data/week-review-sample.csv
```

댓글은 글 객체의 `comments` 배열에 저장되며, 분석 시 제목·본문과 함께 개념/토픽 매칭에 사용됩니다. 수치, 비율, 토픽 단서가 있는 댓글은 정보성 점수에 작은 가중치로 반영됩니다.

댓글 페이지를 더 깊게 확인해야 하면 다음처럼 조정할 수 있습니다.

```powershell
python -m dc_profiler.cli hydrate data/week.jsonl --limit 100 --comments --max-comment-pages 30
```

## 애매한 글/은어 검토

정확도를 올릴 때는 무작위 샘플보다 “시스템이 헷갈려하는 글”을 먼저 보는 편이 효율적입니다.

```powershell
python -m dc_profiler.cli review-ambiguous data/week.jsonl --output data/ambiguous-review.csv
```

이 CSV는 다음 조건에 걸린 글을 우선 모읍니다.

- 정보성 점수가 임계값 근처인 글
- 점수는 낮지만 댓글이 많은 글
- 질문글인데 댓글 토론이 많은 글
- 잡담 카테고리지만 커피 토픽이 잡힌 글
- 본문은 짧지만 댓글이 있는 글
- 개념 사전에 없는 후보 용어가 많은 글

CSV에서 사용자가 채우면 좋은 열은 다음입니다.

- `label`: `useful`, `noise`, `unsure`
- `term_notes`: 모르는 줄임말/은어의 뜻
- `notes`: 왜 유용하거나 무시해도 되는지에 대한 짧은 메모

예를 들어 `candidate_terms`에 `상롱수프` 같은 표현이 나오면 `term_notes`에 뜻이나 맥락을 적어두고, 이후 사전에 반영합니다.

## 평가 원칙

- 욕설은 분석 대상에서 완전히 제거하지 않고 표시용 텍스트에서 마스킹합니다.
- 은어는 제거하지 않고 표준 개념 태그로 확장합니다.
- 댓글 수가 많다는 사실만으로 정보글로 보지 않습니다.
- 추천 수와 개념글 여부는 보조 신호일 뿐 정답으로 취급하지 않습니다.
- 고닉 랭킹은 최소 3개 이상의 hydrated 샘플이 있을 때만 부여합니다.
- 댓글까지 포함한 랭킹은 “작성자 본문 정보력”과 “글타래 전체 정보성”이 섞일 수 있으므로, 실험 결과를 보고 분리할 예정입니다.

## 현재 범위

- 최근 게시글 목록/본문/댓글 수집
- JSONL 저장 및 증분 병합
- 은어·약어 표준 개념 매핑
- 욕설, URL, 반복 문구, 앱 서명 정리
- 레시피 수치, 장비명, 비교·실험 표현 기반 정보성 점수
- 리뷰 CSV 생성 및 간단한 precision/recall/F1 평가
- 고닉 기준 분야별 기여도 프로파일 생성

다음 단계는 댓글 포함 샘플을 라벨링해서 “본문은 약하지만 댓글이 좋은 글”을 얼마나 잘 잡는지 확인하는 것입니다.
