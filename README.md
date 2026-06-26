# dc_profiler

디시인사이드 커피 마이너 갤러리의 최근 게시물을 수집하고, 커뮤니티 은어를
표준 개념으로 확장한 뒤 정보성 게시물을 찾아내기 위한 실험 프로젝트입니다.

첫 단계의 목표는 완성된 검색 서비스가 아니라 다음 가설을 검증하는 것입니다.

1. 최근 글을 안정적으로 수집할 수 있는가?
2. 욕설·앱 서명·반복 문구 같은 잡음을 줄이면서 본래 정보를 보존할 수 있는가?
3. 커갤 약어와 변형어를 표준 개념으로 연결할 수 있는가?
4. 규칙 기반 점수만으로 정보성 글을 어느 정도 선별할 수 있는가?
5. 고정닉 사용자의 분야별 정보 기여도를 증거와 함께 누적할 수 있는가?

## 빠른 실행

```powershell
python -m pip install -r requirements.txt
python -m dc_profiler.cli collect --pages 1 --output data/recent.jsonl
python -m dc_profiler.cli analyze data/recent.jsonl
```

`collect`는 공개 목록과 본문을 낮은 요청 빈도로 읽습니다. 사이트에 부담을 주지
않도록 기본 지연 시간이 설정되어 있습니다. 상단 고정 공지는 최신 글과 작성자
통계를 왜곡하므로 기본적으로 제외하며, 필요하면 `--include-notices`를 사용합니다.

최근 7일 전체를 증분 수집하고 검토용 CSV를 만들려면:

```powershell
python -m dc_profiler.cli collect --days 7 --metadata-only --output data/week.jsonl
python -m dc_profiler.cli hydrate data/week.jsonl --limit 300
python -m dc_profiler.cli analyze data/week.jsonl
python -m dc_profiler.cli review data/week.jsonl --output data/week-review.csv
python -m dc_profiler.cli review data/week.jsonl --sample-size 120 --output data/week-review-sample.csv
```

CSV의 `label` 열에 `useful`, `noise`, `unsure` 중 하나를 입력한 뒤 평가합니다.
검토 CSV에는 기본적으로 본문까지 수집된 글만 포함됩니다.
`--sample-size`를 사용하면 점수 상·중·하 구간을 고르게 섞은 작은 검토 세트를
만들 수 있습니다.

```powershell
python -m dc_profiler.cli evaluate data/week-review.csv --threshold 30
```

같은 수집 명령을 다시 실행하면 기존 게시물 번호를 건너뛰고 새 글만 추가합니다.
일주일치처럼 글이 많은 기간은 먼저 목록 메타데이터를 모은 뒤 정보성 말머리,
제목 단서, 반응 수치와 약 10%의 대조군을 우선순위로 본문을 가져옵니다.

## 평가 원칙

- 욕설은 분석 대상에서 완전히 삭제하지 않고 표시용 텍스트에서 마스킹합니다.
- 은어는 잡음으로 제거하지 않고 표준 개념 태그로 확장합니다.
- 작성자 랭크는 사람에 대한 평판 점수가 아니라 분야별 정보 기여도입니다.
- 표본이 3개 미만인 작성자에게는 랭크를 부여하지 않습니다.
- 추천 수와 개념글 여부는 신호일 뿐, 정보 품질의 정답으로 취급하지 않습니다.
- 초기 정보성 임계값은 30점이며, 표본을 직접 라벨링한 뒤 조정할 예정입니다.

## 현재 범위

- 최근 게시물 목록과 본문 수집
- 약어·별칭 정규화
- 앱 서명, URL, 반복 공백, 욕설 등 표시용 잡음 정리
- 레시피 수치, 장비명, 비교·실험 표현 등의 정보성 점수
- 고정닉 ID를 기준으로 분야별 기여 통계 생성

댓글 수집, 의미 임베딩, 알림, 데이터베이스는 이 실험의 정확도를 확인한 뒤
추가합니다.
