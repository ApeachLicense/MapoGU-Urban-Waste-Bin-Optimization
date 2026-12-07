# Data sources and acquisition specification

초기 수집에는 공공데이터포털 API와 서울시·마포구 공식 공개 다운로드를 사용했다. 공공데이터포털 인증 키는 상가·관광정보에서 검증했다. 서울시 생활인구 Open API는 D-4 하루분을 제공하므로 분석 기간인 2026년 9~11월은 공개 월별 압축 파일로 확보했다.

| Source | Official page | Key | Fields to verify |
| --- | --- | --- | --- |
| 기존 휴지통 | [전국휴지통표준데이터](https://www.data.go.kr/data/15129450/standard.do) | 공개 JSON | `CTPV_NM`, `SGG_NM`, `LAT`, `LOT`, `CRTR_YMD` |
| 서울 가로휴지통 | [서울시 설치정보](https://data.seoul.go.kr/dataList/OA-15069/F/1/datasetView.do) | 공개 XLSX | 자치구, 설치위치, 세부 위치 |
| 마포구 휴지통 | [마포구 설치현황](https://www.data.go.kr/data/15086841/fileData.do) | 공개 CSV | 도로명주소, 세부위치, 데이터기준일자 |
| 250m 내국인 생활인구 | [OA-22784](https://data.seoul.go.kr/dataList/OA-22784/S/1/datasetView.do) | 공개 월별 ZIP, Open API는 `SEOUL_API_KEY` | 일자, 시간, 행정동코드, 250M격자, 생활인구합계 |
| 250m 단기외국인 생활인구 | [OA-22786](https://data.seoul.go.kr/dataList/OA-22786/S/1/datasetView.do) | 공개 월별 ZIP, Open API는 `SEOUL_API_KEY` | 일자, 시간, 행정동코드, 250M격자, 생활인구합계 |
| 250m 격자 도형 | [서울 격자 파일](https://data.seoul.go.kr/dataVisual/seoul/seoulStay.do) | 공개 ZIP(SHP) | 격자 ID, 도형, EPSG:5179 |
| 마포구 경계 | [마포구 원클릭도시정보 경계](https://www.data.go.kr/data/15150317/fileData.do) | 공개 ZIP(SHP) | `LP_AA_SGG`의 `SGG_CD=11440`, EPSG:2097 |
| 보행 후보 공간 | [마포구 지구단위계획 상세](https://www.data.go.kr/data/15136218/fileData.do) | 공개 ZIP(SHP) | 보행자전용도로·공공보행통로 면 도형, EPSG:2097 |
| 정류소 후보 | [서울시 버스정류소 위치정보](https://data.seoul.go.kr/dataList/OA-15067/S/1/datasetView.do) | 공개 XLSX | 2026-11-02 정류소 위치와 가로변 유형 |
| 250m 체류인구 (선택) | [OA-22892](https://data.seoul.go.kr/dataList/OA-22892/S/1/datasetView.do) | SEOUL_API_KEY | 체류시간 및 인구 정의 |
| 상가(상권)정보 | [15012005](https://www.data.go.kr/data/15012005/openapi.do) | DATA_GO_KR_API_KEY | 상가 ID, 업종, 경도, 위도, 주소 |
| 관광정보 | [15101578](https://www.data.go.kr/data/15101578/openapi.do) | DATA_GO_KR_API_KEY | contentid, contenttypeid, mapx, mapy |

## Endpoint notes
- 상가정보는 `https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong`에 `divId=signguCd`, `key=11440`, `type=json`을 전달한다.
- 국문 관광정보는 `https://apis.data.go.kr/B551011/KorService2/areaBasedList2`에 `lDongRegnCd=11`, `lDongSignguCd=440`, `MobileOS=ETC`, `MobileApp=RPYFinalReport`, `_type=json`을 전달한다. 유형별 선별은 분석 단계에서 수행한다.
- 두 API의 `serviceKey`는 로컬에서 읽고 `pageNo`와 `numOfRows`를 사용해 전체를 조회한다. 요청 URL에서 키를 제외하고 원본 페이지, 수집 시각, 필터, 행 수, SHA-256을 기록한다.
- 서울시 Open API 서비스명은 내국인 `Se250MSpopLocalResd`와 단기외국인 `Se250MSpopFornTempResd`다. 명세의 제공 범위는 서울시 기준 D-4 하루분이다. 두 서비스의 개인 키 인증은 이번 수집에서 검증하지 않았다.

## 2026-12-06 수집과 초기 검증

| 자료 | 저장 위치 | 초기 검증 |
| --- | --- | --- |
| 마포구 상가 | `data/raw/stores/` | 32,373행, JSON 33페이지. 마포구 필터 적용. |
| 마포구 관광정보 | `data/raw/tourism/` | 523행, JSON 6페이지. 관광지 외 관광정보 유형 포함. |
| 내국인·단기외국인 생활인구 | `data/raw/population_domestic/`, `data/raw/population_short_term_foreign/` | 2026년 9~11월 각 3개 ZIP. 양쪽 모두 91일자 CSV 목록 확인. CSV는 CP949. |
| 서울 250m 격자 | `data/raw/population_grid/` | 10,125개 격자, EPSG:5179. 각 월 첫날 마포구 생활인구의 모든 격자 ID를 `CELL_ID`와 결합 가능. |
| 전국 휴지통 표준 | `data/raw/waste_bins/national_standard_page_0001.json` | 전국 4,180행. 마포구 273행은 모두 위·경도 포함, 좌표쌍 198개. 마포구 행의 기준일은 2025-11-28. |
| 서울시·마포구 설치대장 | `data/raw/waste_bins/` | 서울시 2025-11 XLSX, 마포구 2026-03-05 CSV 265행. 두 원본 모두 위·경도 열 없음. |

초기 공간 분석은 2025-11-28 전국 표준데이터의 마포구 좌표를 기존 시설로 사용한다. 좌표가 같은 여러 행은 시설 유형 또는 복수 설치를 확인하고, 거리 계산에서는 같은 위치로 처리할 수 있다. 최신 대장과 기존 좌표의 기준일 차이는 설치·철거 이력과 현장 확인으로 검증한다.

2026-03-05 마포구 설치대장의 `도로명주소` 열에는 지번도 적혀 있다. 도로명주소와 세부위치가 일치한 131행에 더해, 법정동·본번·부번·산 여부를 정규화한 지번과 세부위치·쓰레기 유형이 같은 43행을 이전 좌표에 대응했다. 대조 결과는 `data/processed/mapo_bin_registry_comparison.csv`에 저장한다. 별도 검토표 `data/processed/mapo_bin_location_review.csv`의 미확정 91행 중 34행에는 서울시 파일에서 ARS 번호가 유일하게 일치한 정류소의 기준점이 들어 있다. 이 기준점은 휴지통 실측 좌표와 구분한다. [정류소 위치 출처](https://data.seoul.go.kr/dataList/OA-15067/S/1/datasetView.do)

단기외국인 CSV의 월별 첫날 표본 3개에서 헤더는 24개 열, 데이터 행은 33개 필드였다. 생활인구 합계 분석은 Pandas에서 `encoding="cp949", index_col=False, usecols=range(5), dtype=str, keep_default_na=False`로 확인한 앞 5개 열을 사용한다. `행정동코드`의 공백을 제거하고 마포구 접두어 `11440`으로 제한한 뒤 `250M격자`를 도형의 `CELL_ID`에 연결한다. 국가별 열의 위치는 정의서 확인이 필요하다.

상가·관광정보는 2026-12-06 API 조회 시점의 스냅샷이다. 생활인구 관측 기간과 시설별 기준일의 차이를 보고서에 기록한다. 서울 생활인구 원자료는 서울특별시·KT 통신데이터로 출처를 표시하고, 비식별 표시 `*`를 보존한다. [내국인 생활인구 이용조건](https://data.seoul.go.kr/dataList/OA-22784/S/1/datasetView.do) · [단기외국인 생활인구 이용조건](https://data.seoul.go.kr/dataList/OA-22786/S/1/datasetView.do)

## Provenance and data contract
원본 파일은 data/raw/{source}/ 아래 로컬 저장. 각 수집에 source URL(키 제거), 수집 시각 KST, 데이터 기준일, 필터, 페이지 수, 행 수, 응답 형식, 이용조건, checksum을 기록. 공식 파일은 원본 보존. 실패/누락도 별도 기록.

가공 데이터 목표 스키마 (실제 API 필드명이 아님):
- grid: grid_id, geometry, population_domestic, population_short_term_foreign, food_count, convenience_count, tourism_weight, demand_weight
- bins: bin_id, longitude, latitude, source, reference_date, geocode_status
- candidates: candidate_id, longitude, latitude, feasibility_status

경도/위도는 WGS84로 저장하고 거리 계산 시 공식 좌표계 확인 후 미터 단위로 변환. 수요 데이터와 공급 데이터의 기준일 차이, 격자 누락, 관측 시점 및 인구 집계법을 보고한다.
