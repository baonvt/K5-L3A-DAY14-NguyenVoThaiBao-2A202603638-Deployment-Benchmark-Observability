# Benchmark & Observability Report · Day 14

**Họ tên:** Nguyễn Võ Thái Bảo · 2A202603638  
**Ngày chạy:** 26/11/2026 (GMT+7)  
**Môi trường:** Intel Core i7-12700H, Python 3.12 cho load/eval local. Stack production dùng Docker Desktop 4.92.0, Engine 29.8.0, Linux/WSL2 (20 CPU logic, 7,59 GiB RAM cho Docker). Mỗi replica của stack benchmark có 1 worker, giới hạn 0,5 CPU và 256 MiB.

## 1. SLO của agent

| SLI | Mục tiêu lab | Lý do |
|---|---|---|
| Latency đầu cuối của `POST /ask` | p95 < 500 ms | Theo dõi thời gian chờ của phần lớn người dùng, kể cả khi có một nhóm request chậm |
| Tỉ lệ lỗi của `/ask` | < 2% | Cho phép một lượng nhỏ lỗi upstream mô phỏng, phát hiện thất bại kéo dài |
| Accuracy trên golden dataset | ≥ 85% ở CI, 100% sau khi sửa KB | Khi chỉnh retrieval, giữ được cả 23 ca kiểm thử đã biết |

Script load so sánh bằng `<=` tại hai ranh giới. Tất cả số đo dưới đây nằm ngoài đúng hai điểm biên nên cách ghi ngưỡng không đổi kết quả.

## 2. Benchmark hiệu năng · develop

### 2.1. Concurrency, throughput và latency

Mỗi lần chạy gửi 300 request tới cùng agent v2 ở cổng 8002. Error rate tính trên toàn bộ 300 lượt. Mỗi mức concurrency được đo một lần.

| Concurrency / báo cáo gốc | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---:|---:|---:|---:|---:|---|
| [1](reports/load_v2_c1.json) | 4.09 | 202.3 | 233.8 | 1703.2 | 1.33% | PASS |
| [10](reports/load_v2_c10.json) | 33.11 | 195.9 | 1662.7 | 1717.8 | 0.67% | FAIL · p95 |
| [50](reports/load_v2_c50.json) | 105.03 | 209.0 | 356.5 | 1734.6 | 0.67% | PASS |
| [100](reports/load_v2_c100.json) | 44.07 | 571.3 | 4590.5 | 4994.5 | 0.67% | FAIL · p95 |

Thông lượng tăng đến 105,03 RPS ở concurrency 50 rồi giảm xuống 44,07 ở mức 100. Ở mức 100, cả median lẫn p95 tăng mạnh. Ở mức 10, p90 vẫn là 229,8 ms trong khi p95 là 1.662,7 ms. Tỉ lệ mock chậm ngẫu nhiên và số mẫu mỗi lượt có thể làm p95 rơi vào các nhóm latency khác nhau. Số đo từ client dùng chung máy với server chưa tách được hàng đợi ở client, CPU của server hay tác động của các tiến trình Docker.

### 2.2. Phần đuôi của phân bố latency

Giữ 300 request và concurrency 20, khởi động lại v2 khi thay `MOCK_SLOW_RATE`.

| Xác suất chậm / báo cáo gốc | Avg (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| [0](reports/load_v2_slow_0.json) | 194.5 | 232.4 | 245.0 |
| [0.03](reports/load_v2_slow_0.03.json) | 251.1 | 243.7 | 1714.9 |
| [0.1](reports/load_v2_slow_0.1.json) | 347.3 | 1688.4 | 1719.6 |

Khi chuyển từ 0 sang 3%, p99 tăng từ 245,0 lên 1.714,9 ms, trong khi p95 vẫn dưới 250 ms. Với 10% request chậm, p95 cũng vượt 1,6 giây. Average chia đều thời gian chờ trên mọi lượt, nên ở mức 10% vẫn dưới 350 ms dù một nhóm người dùng phải chờ lâu hơn nhiều.

## 3. Benchmark chất lượng · golden dataset

Chạy eval trước và sau khi sửa trên cùng 23 câu. Đặt `MOCK_ERROR_RATE=0` trong ba lượt eval local để cô lập thay đổi về nội dung. Các lượt load ở mục 2 dùng lỗi ngẫu nhiên mặc định. USD là giá mô phỏng của mock.

| Chỉ số | [v1](reports/eval_v1.json) | [v2 ban đầu](reports/eval_v2.json) | [v2 sau sửa](reports/eval_v2_fixed.json) |
|---|---:|---:|---:|
| Accuracy | 1/23 (4.35%) | 21/23 (91.30%) | 23/23 (100.00%) |
| Token trung bình/câu | 56.3 | 109.1 | 112.9 |
| Tổng cost (USD) | 0.000394 | 0.000762 | 0.000784 |
| Cost/câu đúng (USD) | 0.00039375 | 0.00003627 | 0.00003407 |
| Quality gate theo lần chạy | FAIL (ngưỡng 80%) | PASS (ngưỡng 80%) | PASS (ngưỡng 100%) |

| ID | Keyword thiếu | Cách sửa tài liệu truy xuất |
|---|---|---|
| `security-02` | token, hết hạn, chữ ký | Thêm entry cho JWT, mô tả cách xác minh chữ ký, hạn dùng và khác biệt với API key |
| `scaling-03` | cpu, memory, custom metrics | Thêm entry HPA, mô tả scale pod bằng CPU, memory hoặc custom metrics như độ dài hàng đợi |

v2 có thêm bước retrieval, gửi nhiều token hơn và tăng tổng cost. Cost cho một câu đúng giảm từ 0,00039375 xuống 0,00003407 USD sau sửa. Danh sách regressions ở gate cuối là `[]`. Median latency trong eval tăng từ 182,5 lên 203,2 ms; 23 mẫu chỉ đủ mô tả lượt eval này. Phân bố latency dưới tải nằm ở mục 2.

Job `eval` chạy trên pull request, khởi động v2 với lỗi upstream tắt, rồi chạy `run_eval.py --min-accuracy 0.85 --baseline ../../../reports/eval_v2_fixed.json`. Exit code 1 làm job thất bại nếu accuracy thấp hoặc có câu từng đúng bị sai. Chọn job này làm required status check trong branch protection để GitHub chặn merge. [Workflow](.github/workflows/eval.yml)

## 4. Observability stack · production

### 4.1. Metrics, dashboard và phân tải

![Dashboard Grafana khi có tải](screenshots/grafana-dashboard.png)

Với 30 người dùng Locust, ramp-up 5 người/giây và 2 replica, Prometheus đo trên cửa sổ một phút: p95 **291,1 ms**, average **221,1 ms**. p95 là ước lượng từ histogram bucket. Hai replica xử lý **9,44** và **9,24** request `/ask` mỗi giây. Tốc độ token đầu vào là **1.419,84/s**, đầu ra **736,31/s**. Prompt của v2 chứa system prompt, tài liệu truy xuất và câu hỏi, trong khi câu trả lời mock chỉ là một đoạn ngắn. [Truy vấn và kết quả gốc](reports/golden_signals.json)

Exercise 7.1 dùng counter `http_requests_total` cho số request tích lũy, gauge `agent_in_flight_requests` cho số request đang chạy, và histogram `http_request_duration_seconds` cho phân bố độ trễ. Histogram mới `agent_question_length_chars` quan sát trước khi gọi LLM. Gửi riêng câu `Docker?` cho ra `_count=1` và `_sum=7`. Dùng route template hoặc `unmatched` để nhiều URL lạ cùng đi vào một label hữu hạn. Việc thêm `user_id` hay URL thô sẽ tạo series theo từng giá trị.

Qua Nginx, `GET /metrics` trả 404. Prometheus dùng DNS nội bộ để scrape trực tiếp từng replica theo chu kỳ 5 giây. Khi agent có thể scale về 0, cần đối chiếu số replica mong muốn hoặc dùng telemetry từ nền tảng để phân biệt không có instance với lỗi scrape.

### 4.2. Thí nghiệm gây lỗi

![Hai cảnh báo đồng thời firing](screenshots/prometheus-alert-firing.png)

Giữ tải 30 user. Áp dụng A và B cùng lúc để chụp hai cảnh báo đang firing trong một ảnh. Mốc 0 là lúc bắt đầu áp dụng Compose, đọc Alerts API mỗi 2 giây. Cả hai chuyển sang pending sau 26,5 giây. Prometheus xét rule mỗi 5 giây. `promtool test rules` trên file unit test đi kèm trả `SUCCESS`. [Lịch sử A/B](reports/chaos_alerts.json) · [Thí nghiệm bổ sung](reports/chaos_extra.json)

| Thí nghiệm | Kết quả quan sát | Thời gian từ thay đổi | Panel liên quan |
|---|---|---:|---|
| A · `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` firing, lỗi 22,30% ở lần đọc đầu | 87,1 s | Error rate |
| B · `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` firing, p95 1,900 s | 147,6 s | Latency p95 |
| C · `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` firing, tốc độ chi mô phỏng 15,38 USD/giờ | 140,7 s | Cost burn rate |
| D · Pause một replica | `AgentInstanceDown` firing, giá trị `up=0`; đã unpause sau phép đo | 40,5 s | Instances up |
| E · `AGENT_VERSION=v1` | Khi quan sát, danh sách alert rỗng, nhưng eval chỉ đạt 1/23 và trả exit code 1 | 296,4 s sau khi đổi | Phiên bản đang chạy |

Với `for: 0s`, một lần đánh giá vượt ngưỡng có thể đánh thức người trực. Với `for: 30m`, lỗi thật có thể kéo dài nửa giờ trước khi phát cảnh báo. Đổi model hoặc retrieval có thể phá chất lượng khi latency và HTTP vẫn tốt. Một golden canary theo phiên bản, chấm theo nhóm câu hỏi, sẽ phát hiện trường hợp này. [Eval v1 qua stack production](reports/eval_chaos_v1.json)

### 4.3. Tìm nguyên nhân bằng trace

Trace chậm nhất tìm được trong cửa sổ log khảo sát 100 giây là `bbe8cafe2cf30e6d9edd09e28f9a158e`. Span gốc `POST /ask` **1.733,39 ms**. Phần việc con lâu nhất là `chat mock-llm-small` **1.712,68 ms**, chiếm **98,8%** thời gian toàn request. Retrieval chỉ mất **16,32 ms**. `agent.run` là span cha bao quanh cả hai. Dòng log tương ứng đo 1.732,2 ms ở middleware, nên thời điểm bắt đầu/kết thúc hơi khác span HTTP. [Ảnh trace chậm](screenshots/jaeger-slow-trace.png) · [Trace và log gốc](reports/trace_slow.json)

```json
{"ts":"2026-11-26T11:37:49.106476+00:00","level":"INFO","service":"observable-agent","instance":"7ab2488a3946","event":"http_request","trace_id":"bbe8cafe2cf30e6d9edd09e28f9a158e","span_id":"c01762a53cfc978b","request_id":"bf16adc27b3e","method":"POST","route":"/ask","status":200,"ms":1732.2}
```

Trace lỗi `05f87e35e766ef081d9dda92291ad004` trả HTTP 503 sau **104,2 ms**. Span gọi mock LLM ghi event `exception` với loại `utils.mock_llm.LLMError`, phù hợp dòng `llm_error` cùng trace ID. Khi tăng lưu lượng thực, có thể giữ tất cả trace lỗi hoặc chậm và lấy mẫu trace bình thường để giảm chi phí thu thập. [Ảnh event lỗi](screenshots/jaeger-error-trace.png) · [Trace và log gốc](reports/trace_error.json)

## 5. Benchmark scaling · Locust headless

100 user, ramp-up 10/s, 2 phút cho mỗi cấu hình. Cả hai lần đo chính thức chỉ bắt đầu sau khi Nginx trả health 200 và số target Prometheus đang up khớp số replica. Mỗi user chờ 0,5–2 giây sau một tác vụ. Bảng dùng dòng `POST,/ask` trong CSV để loại ảnh hưởng của `GET /health`.

| Replica / CSV | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures / requests |
|---|---:|---:|---:|---:|---:|
| [1](benchmark-results/scale_1_stats.csv) | 59,25 | 200 | 460 | 1.700 | 70 / 7.065 |
| [3](benchmark-results/scale_3_stats.csv) | 59,89 | 190 | 240 | 1.700 | 67 / 7.139 |

p95 giảm **47,8%** khi chia tải cho ba process. RPS của `/ask` chỉ tăng khoảng 1,1% ở cùng số user và thời gian nghỉ. p99 vẫn là 1,7 giây ở cả hai cấu hình, phù hợp với thời gian nằm trong span LLM của trace chậm. Mỗi cấu hình được đo một lần, nên chưa thể suy ra công suất tối đa của hệ thống.

Lần thử hạ tầng đầu tiên trả 502 vì Dockerfile mẫu chép thư viện `pip --user` vào `/home/agent/.local` nhưng đặt home của user là `/app`. Đã sửa home thành `/home/agent`, xây lại image và chạy lại cả hai cấu hình.

## 6. Kết luận

1. Khi chỉ 3% request chậm, p99 nhìn thấy vấn đề trước p95. Cần đọc đồng thời phân vị, throughput và error rate.
2. Retrieval tăng token mỗi câu, nhưng số câu đúng tăng đủ nhiều để giảm cost/câu đúng. Gate theo từng câu giúp phát hiện regression sau lần sửa tiếp theo.
3. Dashboard báo đã có độ trễ, còn trace và log chỉ ra phần lớn thời gian nằm ở mock LLM. Tăng số replica cải thiện p95 ở tải này, trong khi p99 vẫn chịu độ trễ upstream.

Nếu vận hành thật, mình sẽ thêm metric thời gian chờ trước khi gọi LLM và cảnh báo tỉ lệ câu đúng theo phiên bản, với số lượng mẫu tối thiểu cho mỗi cửa sổ. Hai tín hiệu này giúp phân biệt nghẽn hàng đợi với lỗi chất lượng.
