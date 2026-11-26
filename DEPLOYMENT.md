# Triển khai agent Part 6

**URL public:** [k5-day14-baonvt-agent.onrender.com/docs](https://k5-day14-baonvt-agent.onrender.com/docs)

Render chạy Docker từ `06-lab-complete/` trên nhánh `main`. Blueprint tạo web service và Key Value ở Singapore, cả hai dùng gói Free. Web service kết nối tới Key Value bằng địa chỉ nội bộ. Render ghi nhận lần triển khai mã nguồn `3a304a8` ở trạng thái **Live**. [Blueprint](06-lab-complete/render.yaml) · [Ảnh Dashboard](screenshots/dashboard.png) · [Giao diện API đang chạy](screenshots/running.png)

## Kiểm tra từ bên ngoài

Ngày 26/11/2026, lúc 18:42 GMT+7, bốn yêu cầu HTTP từ máy khách cho kết quả sau. [Dữ liệu trả về](reports/public_checks.json) · [Ảnh kết quả](screenshots/test.png)

| Yêu cầu | Xác thực | Mã HTTP | Kết quả |
|---|---|---:|---|
| GET `/health` | Công khai | 200 | `{"status":"ok"}` |
| GET `/ready` | Công khai | 200 | `{"ready":true}` |
| POST `/ask` | Thiếu khóa | 401 | `Invalid or missing API key` |
| POST `/ask` | Khóa hợp lệ | 200 | Mock trả lời câu hỏi về Docker |

## Lặp lại phép thử

Trong Bash, đọc khóa do Render tạo từ mục **Environment → AGENT_API_KEY** của web service khi được hỏi. Dòng nhập được ẩn. Lệnh cuối chỉ in mã HTTP.

```bash
BASE=https://k5-day14-baonvt-agent.onrender.com
read -rsp 'AGENT_API_KEY: ' AGENT_API_KEY && echo
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"Docker là gì?"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H "X-API-Key: $AGENT_API_KEY" -H 'Content-Type: application/json' -d '{"question":"Docker là gì?"}'
unset AGENT_API_KEY
```

## Cấu hình đang dùng

| Biến | Nguồn hoặc giá trị |
|---|---|
| `PORT` | Render cấp, Docker khởi động Uvicorn trên cổng này |
| `ENVIRONMENT` | `production` |
| `AGENT_API_KEY` | Secret do Blueprint sinh trên Render |
| `REDIS_URL` | Thuộc tính `connectionString` của Key Value, truyền qua `fromService` |
| `RATE_LIMIT_PER_MINUTE` | 10 mỗi khóa |
| `DAILY_BUDGET_USD` / `MONTHLY_BUDGET_USD` | 1 / 10, tính theo UTC |
| `LOG_LEVEL` | Mặc định của ứng dụng là `INFO` |

Agent dùng mock LLM. Các số USD là chi phí mô phỏng dựa trên token. Gói Free có thể ngủ khi vắng lưu lượng, nên lần gọi đầu sau thời gian nghỉ có thể chậm.
