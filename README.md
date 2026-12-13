# MapoGU Urban Waste Bin Optimization

**공공데이터 기반 마포구 가로쓰레기통 입지 분석**  
Demand-weighted public waste bin placement using geospatial analysis and the Maximal Covering Location Problem (MCLP).

서울 마포구의 생활인구, 상업시설, 관광시설과 기존 가로쓰레기통 위치를 결합하여 제한된 신규 설치 예산에서 잠재 수요의 접근성을 최대화하는 입지를 선정한다. 

## Research report

- [최종 연구 보고서 (PDF)](MapoGU-Waste-Bin-Optimization-Report.pdf) — 23페이지, 연구 방법론·실험 결과·핵심 코드 부록.

## Key results

2026년 9–11월(91일), 250m 격자 444개, 신규 후보지 1,038곳을 대상으로 분석했다. 기준 조건은 서비스 반경 200m, 신규 설치 최대 30곳이다.

| Method | Demand-weighted coverage | Weighted nearest distance | Tourism-area coverage |
|---|---:|---:|---:|
| Existing facilities | 70.5% | 180.9m | 84.5% |
| Random (30-run mean) | 73.3% | 164.2m | 85.5% |
| Population | 73.1% | 164.8m | 84.5% |
| Distance | 76.1% | 147.4m | 85.7% |
| Gap Index | 74.0% | 158.0m | 87.5% |
| Greedy MCLP | 92.7% | 126.8m | 98.4% |
| **MCLP** | **93.0%** | **125.6m** | **98.4%** |

- 기존 시설 대비 수요 가중 커버율 **+22.5%p**.
- 200m 기준 신규 10/30/50개 예산의 커버율: 83.6% / 93.0% / 94.8%.
- 서비스 반경 100/200/300m, 30개 예산에서 각각 56.8% / 93.0% / 99.0%.
- 기존 시설을 최신 대장과 매칭된 마포구 좌표 146곳으로 제한하여 재최적화했을 때 91.1%의 커버율을 기록했으며, 기준 후보 30곳 중 24곳이 유지되었다.
- Greedy 배치는 MCLP보다 0.2%p 낮을 뿐이다. 개선의 대부분은 이미 커버된 수요를 빼고 다음 위치를 고르는 데서 나온다.
- 200m 후보 풀 상한은 94.8%(54곳에서 도달)이며, 30곳이 달성 가능한 개선 폭의 92%를 확보한다.
- 수요 가중치·관광 계수·주간(09–21시) 생활인구·로그 정규화로 수요 정의를 바꿔도 기준 30곳의 손실은 0.42%p 이하다.
- 25m 하위 격자로 평가하면 MCLP 커버율은 85.8%(개선 +17.1%p)로 낮아지고, 하위 격자로 최적화한 해와 같은 정류소는 11곳이다. 결과는 개별 정류소보다 설치 권역으로 해석한다.

위 수치는 원래 연구의 기록된 실험 결과이며 실제 거리 쓰레기 감소율이나 현장 설치 효과를 나타내지 않는다.

## Research background

이전 [ML1-Project](https://github.com/ApeachLicense/ML1-Project)의 다중 데이터 통합·예측 모형 비교와 [2025-Statistics-Analyze-Contest](https://github.com/ApeachLicense/2025-Statistics-Analyze-Contest)의 공간 결합·위험도 지표 설계 경험을 발전시켰다. Python의 데이터 클래스와 함수·모듈 기반 프로그래밍, 공간 데이터 분석을 활용해 현상 분석에서 시설 입지 의사결정으로 확장한다.

## Data

| Data source | Format | Role |
|---|---|---|
| 서울시 250m 내국인·단기외국인 생활인구 | ZIP/CSV | 공개 생활인구 하한 |
| 소상공인시장진흥공단 상가정보 Open API | JSON | 음식업 8,209곳, 편의점 494곳 |
| 한국관광공사 국문 관광정보 Open API | JSON | 관광시설 75곳 |
| 전국휴지통표준데이터 | JSON | 마포구 일반쓰레기 수용 시설의 고유 좌표 192곳 |
| 마포구 가로쓰레기통 설치현황 | CSV | 시설대장 대조 및 민감도 검증 |
| 서울시 버스정류소·마포구 지구단위계획·공간격자 | XLSX/SHP 등 | 1,038개 후보지 및 공간 결합 |

원자료는 배포하지 않는다. 공식 출처, 수집 시점, 관측 기간과 이용조건은 [DATA_SOURCES.md](docs/DATA_SOURCES.md)에 기록되어 있다. 생활인구 출처: 서울특별시·KT, 서울시 통신데이터.

## Methodology

1. Open API JSON 및 공개 파일 수집, 페이지 검증, 매니페스트 및 SHA-256 기록.
2. 생활인구 집계, EPSG:5179 좌표계 변환, 격자와 시설의 공간 결합.
3. 정규화한 인구·음식업·편의점 지표의 가중합으로 잠재 수요 산정.
4. 관광시설의 정책 가중치 및 기존 시설 최근접 거리 반영.
5. 기존 시설 커버와 후보지별 서비스 범위를 포함한 MCLP를 SciPy MILP로 풀이.
6. 무작위·인구순·거리순·Gap순 비교와 예산, 반경, 수요 가중치, 기존 시설 목록 민감도 분석.

### Mathematical formulation

For grid $i$, normalized features define demand $D_i = w_p\tilde P_i + w_f\tilde F_i + w_c\tilde C_i$, where the nonnegative weights sum to one. Tourism priority is represented separately as $W_i = D_i(1+\lambda\tilde T_i)$.

The gap score is $G_i = W_i\min(d_i/r,1)$, where $d_i$ is the distance to the nearest existing facility and $r$ is the assumed service radius.

MCLP:

$$
\max \sum_i W_i y_i
$$

subject to

$$
y_i \le e_i + \sum_{j\in N_i}x_j,\qquad \sum_j x_j\le K,\qquad x_j,y_i\in\{0,1\}.
$$

Here $e_i$ indicates existing coverage, $N_i$ contains candidate sites within radius $r$, and $K$ is the maximum number of new sites.

## Reproduction

Experiments were recorded with Python 3.12.12 on Windows. The repository's environment recommendation is Python 3.11. Use a virtual environment.

```powershell
git clone https://github.com/ApeachLicense/MapoGU-Urban-Waste-Bin-Optimization.git
cd MapoGU-Urban-Waste-Bin-Optimization
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python.exe -m src.check_env
.\.venv\Scripts\python.exe -m pytest -q
```

Set the public data portal Decoding key in `DATA_GO_KR_API_KEY` locally. Do not commit credentials. Seoul/Kakao keys are not required for the recorded public-file/JSON collection path. Skip the copy command if a local .env already exists.

```powershell
.\.venv\Scripts\python.exe -m src.collect_data_go_kr stores tourism
.\.venv\Scripts\python.exe -m src.collect_public_files --bins --grid --spatial --population-month 202609 --population-month 202610 --population-month 202611
.\.venv\Scripts\python.exe -m src.reconcile_bins
.\.venv\Scripts\python.exe -m src.prepare_population
.\.venv\Scripts\python.exe -m src.prepare_spatial
.\.venv\Scripts\python.exe -m src.run_experiments
.\.venv\Scripts\python.exe -m src.run_inventory_sensitivity
.\.venv\Scripts\python.exe -m src.run_extensions
.\.venv\Scripts\python.exe -m src.plot_extensions
.\.venv\Scripts\python.exe -m jupyterlab
```

Run notebooks 01–05 in order for validation, EDA, demand estimation, location analysis and visualizations. Collection endpoints and snapshots may change; reproducing the exact reported results requires the original data snapshots, not simply a new API call. Six monthly population archives total about 1.54GB.

## Repository structure

```text
config/          Experiment settings
data/            Local raw, processed and spatial data (ignored)
docs/            Data provenance and recorded research results
notebooks/       Validation, EDA and visualization
src/             Collection, preparation, optimization and evaluation
tests/           Offline tests
results/         Local generated results (ignored)
.env.example     Credential template
requirements.txt
```

## Limitations

- 생활인구와 상점 수는 실제 쓰레기 발생량이 아닌 잠재 수요 대리변수다. 비식별 인구와 일부 외국인 집단의 누락이 있다.
- 기존 시설 위치와 상가·관광 데이터의 기준일이 다르다. 최신 대장과의 대조는 일부 시설의 좌표만 확인한다.
- 250m 격자 대표점과 직선거리 기반 접근성은 실제 보행 경로 및 장애물을 반영하지 않는다. 하위 격자 평가는 격자 안 수요가 균등하다고 가정한다.
- 후보지는 현장 설치 가능성이 확정된 지점이 아니며 설치·수거 비용, 용량, 보행 안전과 허가를 검토해야 한다.
- 가중치별 커버율은 분모가 달라 직접적인 성능 순위로 해석하지 않는다.

## References

- Church, R. & ReVelle, C. (1974). The maximal covering location problem. [DOI](https://doi.org/10.1007/BF01942293)
- Rossit, D. G. & Nesmachnow, S. (2022). Waste bins location problem: A review of recent advances. [DOI](https://doi.org/10.1016/j.jclepro.2022.130793)
- Current, J. R. & Schilling, D. A. (1990). Analysis of errors due to demand data aggregation. [DOI](https://doi.org/10.1111/j.1538-4632.1990.tb00199.x)

**Tech stack:** Python · Pandas · NumPy · GeoPandas · Shapely · SciPy MILP · Matplotlib · Jupyter

