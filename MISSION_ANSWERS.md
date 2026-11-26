# Day 14 · Mission Answers

## Part 1 · Localhost và production

### 1.1–1.2 · Đọc và chạy bản develop

1. Dòng 17 của `01-localhost-vs-production/develop/app.py` đặt API key ngay trong mã. Khi khóa thật được thêm theo cách này, mọi bản clone và lịch sử Git đều có thể giữ nó. Bản production lấy khóa từ môi trường trong `config.py`.
2. Dòng 18 gắn cả mật khẩu và hostname localhost vào DSN. Trong container, localhost là chính container đang chạy.
3. Dòng 21 bật debug cố định. Việc đổi môi trường sẽ cần sửa code.
4. Dòng 33–38 in câu hỏi, khóa và câu trả lời. Điều này làm lộ dữ liệu trong log và gây khó lọc theo trường.
5. Dòng 51–53 chỉ bind localhost, cố định cổng 8000 và bật reload. Proxy bên ngoài container cần địa chỉ có thể kết nối và cổng do nền tảng cấp.
6. Bản develop thiếu liveness, readiness và bước dọn tài nguyên khi process kết thúc.

Đã chạy FastAPI rồi gọi `POST /ask?question=Docker`. Kết quả thực tế:

```http
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### 1.3 · So sánh

| Thành phần | Develop | Production mẫu | Ý nghĩa vận hành |
|---|---|---|---|
| Cấu hình và secret | Literal trong app | `settings` đọc env | Cùng image có thể dùng các cấu hình staging/production khác nhau |
| HTTP | `question` qua query | JSON body có kiểm tra dữ liệu | Client có hợp đồng dữ liệu rõ ràng |
| Logging | `print` cả khóa | Logger ghi event và độ dài câu hỏi | Có thể truy vấn hành vi mà không cần lưu nội dung nhạy cảm |
| Probes | Chỉ có trang gốc | `/health`, `/ready` | Load balancer có thể chờ instance sẵn sàng |
| Khởi động và tắt | Reload, localhost | Host/port qua cấu hình, lifespan | Container nhận lưu lượng qua proxy và có chỗ dọn kết nối |

Bản production mẫu trả `HTTP 200 {"ready":true}` khi gọi `/ready`.

## Part 2 · Docker

### 2.1–2.3 · Hai Dockerfile và phép đo image

1. Base của bản develop là `python:3.11`. Working directory là `/app`.
2. Dockerfile chép `requirements.txt` trước khi cài thư viện. Thay đổi riêng mã nguồn giữ được cache của lớp cài dependency.
3. `ENTRYPOINT` xác định chương trình chính, còn `CMD` cung cấp lệnh hoặc đối số mặc định. Với Dockerfile develop chỉ có `CMD ["python","app.py"]`, có thể thay cả lệnh khi chạy `docker run IMAGE ...`.
4. Bản advanced cài compiler và dependency ở stage builder. Stage runtime dùng Python slim, chép thư viện đã cài cùng mã cần chạy và đổi sang user không phải root.

Build từ gốc repo. Gọi container develop qua `POST /ask?question=Docker` trả 200 với câu trả lời về đóng gói container. Kích thước dưới đây lấy từ `docker image inspect --format '{{.Size}}'`, dùng MB thập phân cho cả hai dòng.

| Image | Byte | MB |
|---|---:|---:|
| `day14-lab:develop` | 1.667.792.189 | 1.667,79 |
| `k5-day14-docker-agent:latest` (advanced) | 239.815.469 | 239,82 |

Giảm **85,62%**, tính bằng `(1 − 239815469 / 1667792189) × 100`. Cột disk usage trong `docker image ls` làm tròn thành 1,67 GB và 240 MB.

### 2.4 · Stack Compose

```text
Client → Nginx :80 → agent :8000
                      ├─ redis :6379  (state/cache)
                      └─ qdrant :6333 (vector store)
```

Compose khai báo URL Redis và Qdrant qua DNS tên service, chờ cả hai healthcheck trước khi khởi động agent. Mock trả lời ngay trong app. Test qua Nginx cho `GET /health → 200`, body có `status=ok`, `version=2.0.0`. `POST /ask` với JSON `{"question":"Explain microservices"}` cũng trả 200 cùng câu trả lời mock.

## Part 3 · Cloud deployment

### 3.1–3.2 · Render và Railway

Đã đưa agent Part 6 lên Render. Bốn phép thử public lần lượt trả **200 / 200 / 401 / 200**. [API đang chạy](https://k5-day14-baonvt-agent.onrender.com/docs) · [Cấu hình, lệnh curl và ảnh triển khai](DEPLOYMENT.md)

`railway.toml` chọn Dockerfile và đường dẫn health check cho một service. Khi dùng Railway cần khai báo Redis và tham chiếu URL của nó trong biến môi trường của agent. `render.yaml` mô tả cả web lẫn Key Value, chọn cùng region, truyền URL nội bộ bằng `fromService`, và sinh khóa bằng `generateValue`. Cả hai nền tảng cấp cổng qua `PORT`.

### 3.3 · Đọc pipeline Cloud Run

1. Cloud Build cài dependencies và chạy pytest. Trong YAML mẫu, `echo` đứng sau pytest trong cùng shell, nên nếu dùng thật cần bật `set -e` để mã lỗi test chặn build.
2. Step build đợi step test, tạo image với hai tag là commit SHA và `latest`, rồi push các tag lên registry.
3. Sau khi push, `gcloud run deploy` chọn tag SHA, vùng `asia-southeast1`, giới hạn 1–10 instance, 1 CPU, 512 MiB và lấy secret từ Secret Manager.
4. `service.yaml` mô tả cấu hình khai báo tương ứng, gồm concurrency 80, timeout 60 giây, probe khởi động `/ready` và liveness `/health`. Pipeline dùng lệnh deploy trực tiếp.

## Part 4 · API security

### 4.1 · API key

Dependency `verify_api_key` đọc header `X-API-Key`. Bản develop trả 401 khi thiếu và 403 khi sai. Để rotate, cấp key mới qua env, cập nhật client và triển khai lại các worker. Part 6 dùng 401 cho cả hai trường hợp theo hợp đồng K5.

```http
HTTP/1.1 401 Unauthorized
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

HTTP/1.1 403 Forbidden
{"detail":"Invalid API key."}

HTTP/1.1 200 OK
{"question":"Docker","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### 4.2–4.3 · JWT và rate limit

`POST /auth/token` với tài khoản demo `student` trả 200. Server ký JWT HS256 chứa người dùng, vai trò và thời điểm hết hạn. Client gửi `Authorization: Bearer <token>`. Server kiểm tra chữ ký và hạn dùng trước khi chọn hạn mức theo vai trò. Trong vòng lặp 20 lần, các lượt 1–10 trả 200, các lượt 11–20 trả 429. Trích phản hồi lượt 11:

```http
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Bản mẫu dùng sliding window theo username bằng deque timestamp trong RAM. Admin có hạn mức riêng 100 request/60 giây, user 10. Quyết định về quyền dựa trên role trong JWT đã xác minh. Part 6 dùng Redis sorted set, thời gian Redis và Lua để kiểm tra rồi ghi nhận nguyên tử trên nhiều worker.

### 4.4 · Ngân sách

Trong bài toán nhiều tài khoản, định danh tính tiền phải lấy từ thông tin xác thực, tạo khóa Redis theo user và tháng UTC. Cộng số đã dùng với chi phí ước lượng trước khi gọi LLM, trả 402 nếu vượt 10 USD. Khi sang tháng, dùng khóa kỳ mới và để kỳ cũ hết TTL. Trong Part 6 chỉ có một API key hợp lệ, nên ngân sách ngày/tháng thuộc chung dịch vụ. Mỗi request giữ trước mức tối đa có thể phát sinh từ mock bằng một lệnh Lua nguyên tử, sau đó hoàn phần chưa dùng bằng transaction. Rate limit khống chế số lượt gọi theo phút, còn budget ràng buộc tổng tiền theo token.

## Part 5 · Scaling và reliability

### 5.1–5.2 · Probes và SIGTERM

Agent develop trả 200 cho `/health` và `/ready`, với `ready=true`. Ở Part 6, liveness kiểm tra process, readiness kiểm tra được khóa và Redis PING. Khi Redis mất kết nối, grader ghi nhận `/health → 200` và `/ready → 503`.

Khi nhận SIGTERM, Uvicorn dừng nhận request và chờ request đang xử lý kết thúc. Hook lifespan đóng Redis sau đó. Bài test POSIX gửi SIGTERM giữa request nhận được HTTP 200 và process thoát 0. Container cũng thoát với mã 0 trong thời hạn 10 giây. [Output đầy đủ](reports/production_readiness.txt)

### 5.3–5.5 · Phân tải và lịch sử xuyên instance

Đã chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` rồi chạy `python test_stateless.py`. Nginx nhận tại cổng 8080, chuyển `POST /chat` tới các replica. Client dùng lại session ID sau lượt đầu. Năm lượt được phục vụ lần lượt bởi:

```text
1  instance-586ec7
2  instance-7d69c3
3  instance-a6f099
4  instance-586ec7
5  instance-7d69c3
Total messages: 10
```

Một lần đọc history trả đủ 5 câu hỏi và 5 câu trả lời vì mỗi replica dùng cùng session trong Redis. Nếu chỉ lưu dict ở RAM, replica kế tiếp có thể thấy lịch sử rỗng. Script thử nghiệm đổi instance thông qua Nginx trong lúc cả ba đang chạy.

## Part 6 · Kết quả script chấm gốc

Chạy trong Linux trên Docker Desktop, hai Uvicorn worker, Docker Engine và Redis thật. Lệnh cuối là `python check_production_ready.py --public-url https://k5-day14-baonvt-agent.onrender.com`. [Toàn bộ output](reports/production_readiness.txt)

```text
📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 44/44 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

## AI log

| Yêu cầu gửi Codex | Phần do Codex thực hiện | Cách kiểm chứng thực tế |
|---|---|---|
| Đọc README và các tệp Markdown, triển khai và hoàn thiện lab | Viết app Part 6, Docker/Compose, Blueprint, CI eval và câu trả lời Part 1–5 | Chạy các app mẫu, curl, bài thử 3 replica, script chấm gốc trên Linux và 4 request public |
| Hoàn thiện benchmark và bằng chứng | Chạy baseline, thêm metric độ dài, sửa hai tài liệu truy xuất, sửa đường dẫn home trong Dockerfile Part 7, đọc log và chụp giao diện thật | Đối chiếu tệp JSON/CSV, kiểm tra quality gate, chạy promtool và quan sát Prometheus/Jaeger khi có tải |
| Xác định agent đang gọi model nào | Đối chiếu import và cấu hình runtime | Part 6 dùng `utils.mock_llm.ask`; tên model của Part 7 xuất hiện trong JSON trace và log LLM |

Phần viết, sửa và chạy kiểm thử trên đây do Codex thực hiện trong workspace theo yêu cầu học viên. Chưa có lần tự sửa hoặc tự kiểm tra riêng của học viên được ghi nhận.
