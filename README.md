# MapoGU Urban Waste Bin Optimization

**공공데이터 기반 마포구 가로쓰레기통 입지 분석**  
Demand-weighted public waste bin placement with geospatial analysis and the Maximal Covering Location Problem (MCLP).

> **Problem** 마포구에 가로쓰레기통 30곳을 새로 설치할 수 있다면, 어디에 두어야 기존 시설이 닿지 않는 수요를 가장 많이 커버할 수 있는가?  
> **Approach** 공공 Open API·공개 파일 7종을 직접 수집해 250m 격자 444개의 잠재 수요(생활인구·음식업·편의점, 관광 가중)를 만들고, 기존 시설을 유지한 상태에서 신규 후보 1,038곳 중 30곳을 MCLP(혼합정수계획)로 선택했다.  
> **Result** 200m 반경 수요 가중 커버율 **70.5% → 93.0% (+22.5%p)**. 커버 중복을 고려하지 않는 규칙 기반 배치보다 16.8%p 이상 높았고, 격자 내부까지 나눠 다시 평가해도 **+17.1%p** 개선이 유지됐다.

📄 [최종 보고서 (PDF, 25쪽)](MapoGU-Waste-Bin-Optimization-Report.pdf) — 연구 목적, 데이터, 모형, 결과, 핵심 코드 부록

<p align="center">
  <img src="docs/figures/selected_sites.png" width="49%" alt="기존 일반쓰레기 수용 시설과 MCLP로 선정한 신규 후보 30곳">
  <img src="docs/figures/aggregation_sites.png" width="49%" alt="격자 대표점 수요와 25m 하위 격자 수요로 각각 고른 30곳 비교">
</p>
<p align="center"><sub>왼쪽: 기존 시설(회색)과 선정 후보 30곳(주황). 오른쪽: 격자 대표점 기준 해와 25m 하위 격자 기준 해 비교.</sub></p>

## Key findings

기준 조건: 2026년 9–11월(91일), 250m 격자 444개, 신규 후보 1,038곳, 서비스 반경 200m, 신규 최대 30곳.

| Method | Demand-weighted coverage | Δ vs existing | Weighted nearest distance | Tourism-area coverage |
|---|---:|---:|---:|---:|
| Existing facilities | 70.5% | – | 180.9m | 84.5% |
| Random (30-run mean) | 73.3% | +2.8%p | 164.2m | 85.5% |
| Population order | 73.1% | +2.6%p | 164.8m | 84.5% |
| Distance order | 76.1% | +5.7%p | 147.4m | 85.7% |
| Gap Index order | 74.0% | +3.5%p | 158.0m | 87.5% |
| Greedy MCLP | 92.7% | +22.3%p | 126.8m | 98.4% |
| **MCLP** | **93.0%** | **+22.5%p** | **125.6m** | **98.4%** |

**1. 성과를 만든 것은 최적화 기법보다 "중복 제거"였다.**  
수요가 큰 곳부터 고르는 규칙은 같은 수요권을 반복해 커버한다. 이미 커버된 수요를 빼고 다음 위치를 고르는 Greedy가 MCLP와 0.2%p 차이까지 따라왔다. 두 해의 공통 정류소는 15곳이지만 MCLP 후보의 87%는 150m 안에 Greedy 후보가 있어, 사실상 같은 권역을 고른다.

**2. 30곳 이후의 병목은 예산이 아니라 후보지다.**  
200m 기준 10/30/50곳의 커버율은 83.6% / 93.0% / 94.8%다. 후보를 모두 설치해도 상한은 94.8%(54곳에서 도달)이므로, 30곳이 달성 가능한 개선 폭의 92%를 이미 확보한다. 남은 5.2%는 200m 안에 후보가 없는 수요라 새 후보지 발굴이 필요하다.

<p align="center"><img src="docs/figures/coverage_curves.png" width="90%" alt="서비스 반경별 예산에 따른 수요 가중 커버율"></p>

**3. 개선 효과는 견고하지만, 개별 정류소 선택은 집계 방식에 민감하다.**  
- 수요 가중치·관광 계수·주간(09–21시) 생활인구·로그 정규화로 수요 정의를 바꿔 재최적화해도, 기준 30곳의 손실은 0.42%p 이하였다.
- 기존 시설을 2026년 대장과 연결된 146곳으로 좁혀도 기준 후보 30곳 중 24곳이 유지됐다.
- 반면 25m 하위 격자로 평가하면 커버율은 85.8%로 낮아지고(개선 +17.1%p), 하위 격자 기준으로 최적화한 해와 같은 정류소는 11곳뿐이다. 다만 기준 후보의 70%는 150m 안에 대응 후보가 있다.
- 따라서 결과는 "이 정류소"가 아니라 **반경 200m 안팎의 설치 권역**으로 읽고, 현장에서 권역 안 대체 정류소를 함께 검토한다.

### What this does and does not show

- 보여주는 것: 정의한 잠재 수요 지표 기준으로, 기존 시설을 고려한 신규 배치가 접근성을 얼마나 높이는지와 그 결과가 가정 변화에 얼마나 견고한지.
- 보여주지 않는 것: 실제 투기량·민원 감소 효과. 수요는 대리 지표이며, 외부 결과 지표(민원·수거량)와의 검증은 아직 하지 않았다.

## Data

| Data source | Format | Role |
|---|---|---|
| 서울시 250m 내국인·단기외국인 생활인구 | ZIP/CSV | 격자별 공개 생활인구 하한 |
| 소상공인시장진흥공단 상가정보 Open API | JSON | 음식업 8,209곳, 편의점 494곳 |
| 한국관광공사 국문 관광정보 Open API | JSON | 관광시설 75곳 |
| 전국휴지통표준데이터 | JSON | 마포구 일반쓰레기 수용 시설 고유 좌표 192곳 |
| 마포구 가로쓰레기통 설치현황 | CSV | 시설 대장 대조와 민감도 검증 |
| 서울시 버스정류소, 마포구 지구단위계획, 250m 공간격자 | XLSX/SHP | 신규 후보 1,038곳과 공간 결합 |

원자료는 배포하지 않는다. 공식 출처, 수집 시점, 관측 기간, 이용조건은 [DATA_SOURCES.md](docs/DATA_SOURCES.md)에 정리했다. 생활인구 출처: 서울특별시·KT, 서울시 통신데이터.

## Methodology

1. **수집** — Open API JSON과 공개 파일을 페이지 단위로 수집하고, 전체 건수 검증과 매니페스트(요청 정보, 수집 시각, SHA-256)를 기록.
2. **전처리** — 생활인구를 격자·시간 단위로 집계(비식별값은 대입하지 않고 하한으로 처리), EPSG:5179 변환, 격자·시설·후보지 공간 결합, 2025년 표준데이터와 2026년 구청 대장 대조.
3. **수요 모형** — 정규화한 생활인구·음식업·편의점의 가중합에 관광 우선순위를 곱해 격자 가중치를 만들고, 기존 시설까지의 거리로 Gap 점수 산정.
4. **최적화** — 기존 커버를 고정한 MCLP를 SciPy MILP로 풀고, 해를 거리 계산으로 재검증.
5. **비교·검증** — 무작위·인구순·거리순·Gap순·Greedy 비교, 예산·반경 시나리오, 후보 풀 상한, 수요 정의·시설 대장 민감도, 25m 하위 격자와 상가 점 단위 재평가.

### Mathematical formulation

For grid $i$, normalized features define demand $D_i = w_p\tilde P_i + w_f\tilde F_i + w_c\tilde C_i$ with nonnegative weights summing to one. Tourism priority enters as $W_i = D_i(1+\lambda\tilde T_i)$, and the gap score is $G_i = W_i\min(d_i/r,1)$, where $d_i$ is the distance to the nearest existing facility and $r$ the service radius.

$$
\max \sum_i W_i y_i
\quad \text{s.t.} \quad
y_i \le e_i + \sum_{j\in N_i(r)}x_j \;\; \forall i,\qquad
\sum_j x_j\le K,\qquad x_j,y_i\in\{0,1\}
$$

$e_i$ indicates existing coverage, $N_i(r)$ is the set of candidates within radius $r$ of grid $i$, and $K$ is the maximum number of new sites. Because $y_i \le 1$, two sites covering the same grid add nothing, so the optimum avoids overlapping service areas.

## Reproduction

Python 3.11 이상, 가상환경 사용을 권장한다(기록된 실험은 Windows Python 3.12.12).

```powershell
git clone https://github.com/ApeachLicense/MapoGU-Urban-Waste-Bin-Optimization.git
cd MapoGU-Urban-Waste-Bin-Optimization
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env     # set DATA_GO_KR_API_KEY (Decoding key); never commit it
.\.venv\Scripts\python.exe -m src.check_env
.\.venv\Scripts\python.exe -m pytest -q
```

```powershell
.\.venv\Scripts\python.exe -m src.collect_data_go_kr stores tourism
.\.venv\Scripts\python.exe -m src.collect_public_files --bins --grid --spatial --population-month 202609 --population-month 202610 --population-month 202611
.\.venv\Scripts\python.exe -m src.reconcile_bins
.\.venv\Scripts\python.exe -m src.prepare_population
.\.venv\Scripts\python.exe -m src.prepare_spatial
.\.venv\Scripts\python.exe -m src.run_experiments
.\.venv\Scripts\python.exe -m src.run_inventory_sensitivity
.\.venv\Scripts\python.exe -m src.run_robustness
.\.venv\Scripts\python.exe -m src.plot_robustness
```

검증·EDA·시각화는 `notebooks/` 01–05를 순서대로 실행한다. API와 공개 파일은 갱신되므로, 보고서 수치를 정확히 재현하려면 2026-12-06 수집 스냅샷이 필요하다. 생활인구 월별 압축 원본 6개는 약 1.54GB다.

## Repository structure

```text
config/          Experiment settings (radii, budgets, weights, seed)
data/            Local raw, processed and spatial data (ignored)
docs/            Data provenance, report outline, README figures
notebooks/       Validation, EDA, demand estimation, location analysis, evaluation
src/             Collection, preparation, demand model, MCLP, evaluation, robustness checks
tests/           Offline unit tests
results/         Local generated results (ignored)
```

## Limitations and next steps

- 수요는 생활인구와 상점 수로 만든 대리 지표다. 비식별 인구가 빠진 하한이며, 실제 쓰레기 발생량을 추정하지 않는다.
- 접근성은 격자 대표점 기준 직선거리다. 횡단보도·간선도로 단절 같은 실제 보행 경로는 반영하지 않았다.
- 후보지는 설치 가능성이 확정된 지점이 아니다. 보도 폭, 용량, 수거 동선, 설치 허가, 비용은 현장 검토가 필요하다.
- 다음 단계: (1) 무단투기 민원·수거량 같은 결과 지표로 수요 지표를 외부 검증, (2) 보행 네트워크 거리로 서비스권 재계산, (3) 설치·관리비를 넣은 비용 대비 효과 분석.

## Background

이전 [ML1-Project](https://github.com/ApeachLicense/ML1-Project)의 다중 데이터 통합·예측 모형과 [2025-Statistics-Analyze-Contest](https://github.com/ApeachLicense/2025-Statistics-Analyze-Contest)의 공간 결합·위험도 지표 경험을, 예측에서 시설 입지 의사결정으로 확장한 R-Py 컴퓨팅 기말 프로젝트다.

## References

- Church, R. & ReVelle, C. (1974). The maximal covering location problem. [DOI](https://doi.org/10.1007/BF01942293)
- Rossit, D. G. & Nesmachnow, S. (2022). Waste bins location problem: A review of recent advances. [DOI](https://doi.org/10.1016/j.jclepro.2022.130793)
- Current, J. R. & Schilling, D. A. (1990). Analysis of errors due to demand data aggregation. [DOI](https://doi.org/10.1111/j.1538-4632.1990.tb00199.x)

**Tech stack:** Python · pandas · NumPy · GeoPandas · Shapely · SciPy MILP · Matplotlib · Jupyter · pytest
