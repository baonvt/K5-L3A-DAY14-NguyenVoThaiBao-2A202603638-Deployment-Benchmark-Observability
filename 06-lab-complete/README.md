# Part 6 · Agent FastAPI với Redis

## Chạy bằng Docker Compose

Từ thư mục `06-lab-complete/`, chạy các lệnh sau với Bash. Khóa được tạo trên máy và giữ trong phiên shell hiện tại.

```bash
cp -n .env.example .env
export AGENT_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up -d --build
curl -fsS http://localhost:8000/health
curl -fsS http://localhost:8000/ready
curl -fsS http://localhost:8000/ask -H "X-API-Key: $AGENT_API_KEY" \
  -H 'Content-Type: application/json' -d '{"question":"Docker là gì?"}'
docker compose down
```

Biến môi trường của shell ở ví dụ trên có ưu tiên cao hơn `.env`. Có thể lưu khóa riêng vào `.env` để tái sử dụng. Chạy trực tiếp cần Redis và `pip install -r requirements.txt`, sau đó dùng `uvicorn app.main:app --env-file .env --workers 2`.

## Hợp đồng HTTP

| Đường dẫn | Kết quả |
|---|---|
| `GET /health` | 200 khi process còn sống |
| `GET /ready` | 200 khi có khóa và Redis trả PONG, 503 nếu chưa sẵn sàng |
| `POST /ask` | JSON có `question` (1–2.000 ký tự sau khi bỏ khoảng trắng ngoài). 200 kèm câu trả lời và chi phí USD ước lượng |
| Từ chối | 401 khi thiếu/sai khóa, 422 khi input sai, 429 kèm `Retry-After` khi vượt tốc độ, 402 khi không đủ ngân sách, 503 khi Redis không khả dụng |

Mỗi khóa có cửa sổ trượt 60 giây trong Redis, mặc định 10 request. Mỗi lượt gọi giữ trước chi phí tối đa của mock trong cả hai kỳ ngân sách UTC (1 USD/ngày và 10 USD/tháng), sau đó hoàn chênh lệch. Hai worker dùng cùng một Redis. Log ứng dụng xuất JSON, Uvicorn nhận SIGTERM trực tiếp và chờ request đang chạy trước khi đóng Redis.

## Chấm và triển khai

Trên Linux/WSL2 có Python 3.11+ và Docker đang chạy, cài `requirements.txt` rồi chạy `python check_production_ready.py`. Thêm `--public-url "$BASE"` để kiểm tra URL. Kết quả thực nghiệm ở [Mission Answers](../MISSION_ANSWERS.md).

Render dùng Blueprint tại `06-lab-complete/render.yaml`. Hai dịch vụ miễn phí ở Singapore gồm agent Docker và Key Value kết nối nội bộ. Với Railway, chọn thư mục gốc `06-lab-complete`, khai báo Redis và đặt `AGENT_API_KEY` trong biến môi trường. Xem [bài triển khai](../DEPLOYMENT.md) và [hướng dẫn benchmark](benchmark-observability/README.md).
