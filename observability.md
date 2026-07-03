# 관측성(Observability) — 로깅에서 시작한 전체 지도

> 2026-07-03 학습 정리. "로깅"이라는 한 개념에서 출발해 클라우드 네이티브
> 관측성 스택 전체를 훑은 기록.

## 0. Observability(관측성)란

**밖으로 나온 출력(로그·메트릭·트레이스)만 보고, 시스템 내부에서 무슨 일이
벌어지는지 알아내는 능력.** 원래는 1960년대 제어이론 용어("외부 출력으로 내부
상태를 추론")이며, 소프트웨어에서는 아래 **3요소(three pillars)**로 실현한다.

| 신호 | 답하는 질문 | 대표 도구 |
| --- | --- | --- |
| Logs (로그) | 무슨 일이? | Loki, Elasticsearch |
| Metrics (메트릭) | 얼마나? | Prometheus, Thanos |
| Traces (트레이스) | 어디서? | Tempo |

**Monitoring vs Observability**: 모니터링은 *미리 정해둔* 질문에 답(“CPU 80%
넘으면 알림”), 관측성은 *예상 못 한* 질문까지 파고들 수 있는 능력(“어제 이 유저의
결제만 왜 느렸지?”). MSA처럼 복잡한 시스템일수록 후자가 중요해진다.

---

## 1. 로깅 기초

### 로그 레벨 — 중요도 필터

```text
TRACE < DEBUG < INFO < WARN < ERROR < FATAL
```

운영에선 보통 INFO 이상만 남기고, 문제 생기면 DEBUG로 낮춰 상세히 본다.
레벨은 **런타임에 조절 가능한 필터**라는 게 핵심.

### 구조화 로깅(Structured Logging)

평문 대신 JSON 등 기계가 파싱 가능한 형태로 남긴다. 로그를 **데이터베이스
레코드처럼** 다뤄 필터·집계·알림이 가능해진다.

```json
{"time":"2026-07-03T03:14Z","level":"ERROR","event":"payment_failed","user_id":42,"amount":15000}
```

이 로그의 필드(`event`, `user_id`)가 나중에 Loki의 **라벨**이 된다. 구조화를
잘 해둘수록 검색이 쉬워진다.

### 동기 vs 비동기 로깅 — 그리고 내구성 경계

| | 동기(sync) | 비동기(async) |
| --- | --- | --- |
| 속도 | 느림(기다림) | 빠름(안 기다림) |
| 유실 위험 | 없음 | 크래시 시 버퍼 유실 |

핵심 통찰: **내구성(durability)은 없앨 수 없고, "어느 경계까지 보장할지"를
고르는 것이다. 더 강한 보장은 항상 속도·복잡도·비용으로 값을 치른다.**

- 외부 큐(Kafka)로 보내면 유실 구간이 "메모리→디스크"에서 "메모리→큐 ACK"로
  짧아지지만, 인프로세스 버퍼는 여전히 남아 유실 0은 아니다(ACK를 동기로
  기다릴 때만 0). 대신 backpressure(배압)·큐 내구성이라는 새 문제가 생긴다.
- 실무 절충: **앱은 로컬 파일에 빠르게 쓰고(크래시에 안전), 수집 에이전트가
  읽어서 원격으로 전송.** 앱과 로그 인프라를 분리(decoupled)한다.

---

## 2. 로그 파이프라인 — 생성부터 조회까지

```mermaid
flowchart LR
  APP["앱 코드<br/>logger.info(...)"] --> FILE["로컬 파일 / stdout"]
  FILE --> SHIP["수집기<br/>Filebeat / Promtail / Fluent Bit"]
  SHIP --> QUEUE["(선택) Logstash / Kafka"]
  QUEUE --> STORE["저장·검색<br/>Elasticsearch or Loki"]
  STORE --> VIZ["시각화<br/>Kibana or Grafana"]
```

ASCII 버전:

```text
[앱] --> [로컬파일/stdout] --> [수집기] --> [(Logstash/Kafka)] --> [저장소] --> [시각화]
         빠르고 안전(임시)    Filebeat 등    변환/버퍼            ES/Loki       Kibana/Grafana
```

**원칙**: 앱은 stdout/파일로만 뱉고, 수집·전송·저장은 인프라의 책임이다
(12-Factor App). 앱과 인프라가 느슨하게 연결돼 있어야 저장소만 갈아끼울 수 있다.

### 수집기(log shipper) 계열 정리

| 도구 | 소속 | 비고 |
| --- | --- | --- |
| Filebeat | Elastic (Beats 제품군) | "~beat" = Elastic 수집기 |
| Logstash | Elastic | 무거운 변환기. loki output 플러그인으로 Loki에도 전송 가능 |
| Fluentd / Fluent Bit | CNCF | Bit는 경량 버전. 쿠버네티스에서 인기 |
| Promtail / Grafana Alloy | Grafana Labs | Loki native 클라이언트 |

> **회사 사례**: 서버에 Filebeat가 남아있다면, 수집기(Filebeat)는 그대로 두고
> 뒤 목적지만 Elasticsearch → Loki로 바꾼 구조일 가능성이 높다
> (Filebeat → Logstash → Loki). 앱/인프라 분리 덕에 뒷단만 교체 가능.

---

## 3. 저장소 — Elasticsearch vs Loki (색인 철학의 차이)

| | Elasticsearch | Loki |
| --- | --- | --- |
| 색인 대상 | 모든 텍스트(full-text) | **라벨만** |
| 임의 검색 속도 | 빠름 | 라벨 기반은 빠름, 전문검색은 느림 |
| 저장 비용 | 비쌈 | **쌈**(핵심 이유) |
| 운영 난이도 | 높음 | 낮음 |
| 비유 | 책 전체 색인 | 책을 챕터(라벨)로만 분류 |

Loki의 슬로건은 **"Like Prometheus, but for logs"** — 로그 본문은 색인하지 않고
메타데이터 라벨만 색인해 싸고 단순하게 만든 것. Prometheus의 라벨 개념을 그대로
빌려와서, Grafana에서 메트릭과 로그를 같은 라벨로 오갈 수 있다.

**용어 대응**: ELK(Filebeat → Elasticsearch → Kibana)의 각 자리를 PLG 스택
(Promtail → Loki → Grafana)이 대체한다.

---

## 4. 메트릭 — Prometheus의 pull 방식

로그는 앱이 뱉는다(push 느낌). 메트릭은 반대로 **Prometheus가 각 앱의 `/metrics`
주소를 주기적으로 긁어간다(pull).**

### Node/Koa에서 /metrics 노출 (회사 공통 라이브러리 추정 구조)

`prom-client` + Koa 미들웨어 조합:

1. `Counter`/`Histogram`으로 메트릭 그릇 정의 (labelNames로 라벨 지정)
2. 미들웨어에서 `await next()` **앞뒤**로 요청을 감싸 시간·횟수 측정
   (Koa의 양파(onion) 구조)
3. `/metrics` 엔드포인트에서 `register.metrics()`를 텍스트로 출력

```text
http_requests_total{method="GET",route="/users",status="200"} 1234
```

### EKS에서 여러 Pod를 어떻게 긁나 (핵심 질문)

서비스 도메인은 하나지만, Prometheus는 **로드밸런서를 우회하고 각 Pod의 개별
IP로 직접 스크랩**한다. 도메인으로 긁으면 매번 다른 Pod로 가서 데이터가 섞이기
때문.

```mermaid
flowchart TD
  K8S["Kubernetes API<br/>(서비스 디스커버리)"]
  PROM["Prometheus"]
  PA["Pod A 10.0.1.23 /metrics"]
  PB["Pod B 10.0.2.47 /metrics"]
  PC["Pod C 10.0.1.88 /metrics"]
  PROM -->|Pod 목록 조회| K8S
  PROM -->|직접 스크랩| PA
  PROM -->|직접 스크랩| PB
  PROM -->|직접 스크랩| PC
```

- **AWS VPC CNI** 덕분에 각 Pod가 VPC의 진짜 IP를 가져서 직접 접근 가능.
- `kubernetes_sd_configs`(role: pod/endpoints)로 Pod IP 목록을 자동 발견 →
  오토스케일로 Pod가 늘고 줄어도 알아서 추적.
- 각 스크랩에 `instance`/`pod` 라벨이 붙어 Pod별로 분리 저장. 서비스 단위는
  `sum(...) by (app)` 로 합산.
- **pull의 보너스**: 긁으러 갔는데 응답이 없으면 다운으로 판단 → `up` 메트릭으로
  헬스체크가 공짜.

EKS 실무에선 보통 **Prometheus Operator**를 Helm으로 깔고 **ServiceMonitor**
오브젝트로 선언한다(개발자는 이것만 만들면 Pod가 몇 개든 자동 스크랩).

### Thanos — Prometheus의 확장

| Prometheus 단독 한계 | Thanos의 해결 |
| --- | --- |
| 로컬 디스크에만 저장(보관 짧음) | S3 등 오브젝트 스토리지에 장기 보관 |
| 단일 장애점 | 고가용성(HA) |
| 여러 Prometheus 분산 | 하나의 화면에서 통합 조회(global view) |
| 데이터 과다 | 오래된 것 다운샘플링 |

대칭: 메트릭 확장 = Thanos(또는 Grafana Mimir), 로그 = Loki, 트레이스 = Tempo.

---

## 5. Grafana에서 보기

**Grafana는 데이터를 저장하지 않는다.** Prometheus·Loki에 물어봐서 화면에
그려줄 뿐(= TV, 저장소 = 방송국).

1. **Data Source 등록** — "어느 저장소를 볼지" 채널 등록
   (Prometheus, Loki, Tempo 주소). EKS에선 Helm 차트가 자동 등록하기도 함.
2. **질의 언어로 조회**
   - 메트릭 → **PromQL**: `sum(rate(http_requests_total[5m])) by (app)`
   - 로그 → **LogQL**: `{app="payment", level="error"} |= "timeout"`
     (라벨 `{...}`로 좁히고 → `|=`로 텍스트 필터)
3. **Dashboard**에 패널로 고정
4. **3요소 오가기(관측성의 클라이맥스)**: 메트릭 이상 감지 → 그 시각 로그(Loki)
   → 로그의 `trace_id`로 요청 전체 경로(Tempo)로 점프. `trace_id`가 세 요소를
   엮는 열쇠. 이게 Kibana(로그만) 대비 Grafana의 강점.

---

## 6. 설치/운영 — Helm & EKS

**Helm = 쿠버네티스의 패키지 매니저**(Homebrew/npm/apt에 해당). 수십 개 YAML을
**Chart**로 묶어 명령 하나로 설치.

```bash
helm install monitoring prometheus-community/kube-prometheus-stack
```

- **Chart**: 앱을 묶은 패키지(YAML 템플릿) / **Values**: 커스터마이징 설정값 /
  **Release**: 실제 설치된 인스턴스.
- 템플릿 + Values 덕에 같은 차트로 개발=Pod 1개, 운영=Pod 10개 식으로 값만
  바꿔 배포. "앱과 설정의 분리".

---

## 7. 전체 지도 (한 장 요약)

```mermaid
flowchart TB
  subgraph GEN["생성 (앱)"]
    LOG["구조화 로그"]
    MET["/metrics 노출"]
    TRC["trace_id"]
  end
  subgraph PIPE["수집·저장"]
    SHIP["수집기<br/>Filebeat/Promtail"]
    LOKI["Loki (로그)"]
    PROM["Prometheus (메트릭)"]
    THANOS["Thanos (장기보관)"]
    TEMPO["Tempo (트레이스)"]
  end
  GRAF["Grafana<br/>(PromQL/LogQL, 대시보드)"]
  LOG --> SHIP --> LOKI
  MET -->|pull| PROM --> THANOS
  TRC --> TEMPO
  LOKI --> GRAF
  PROM --> GRAF
  TEMPO --> GRAF
  HELM["Helm + EKS"] -.설치·운영.-> PIPE
```

ASCII 요약:

```text
로깅(레벨·구조화·동기/비동기·내구성 경계)
   -> 수집기(Filebeat/Logstash/Promtail/Fluent Bit)
   -> 저장(Elasticsearch vs Loki: 색인 철학)
메트릭(Prometheus pull, /metrics, EKS Pod 개별 스크랩) -> Thanos(확장)
트레이스(trace_id) -> Tempo
   => 전부 Grafana에서 통합 (관측성 3요소, trace_id로 연결)
   => 설치·운영은 Helm + EKS
```

---

## 부록: 미들웨어 분야 구분 (헷갈림 방지)

Koa/Express에서 `app.use(...)`로 꽂는 미들웨어는 생김새가 같아도 분야가 다르다.

| 라이브러리 예시 | 분야 |
| --- | --- |
| helmet | 🛡️ 보안(HTTP 보안 헤더) — 관측성 아님 |
| morgan, winston, pino | 📝 로깅 |
| prom-client, express-prom-bundle | 📊 메트릭 |
