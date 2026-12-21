"""Controller REST mẫu. Endpoint này trả JSON cố định, không gọi service chat."""

from fastapi import APIRouter

# Tương tự @RequestMapping("/api/demo") đặt trên controller của Spring.
router = APIRouter(prefix="/api/demo")


# Tương tự @GetMapping("/hello"). Đường dẫn đầy đủ là GET /api/demo/hello.
@router.get("/hello")
async def hello() -> dict[str, str]:
    # FastAPI chuyển dict thành JSON và mặc định trả HTTP 200.
    return {"message": "Xin chào từ FastAPI!"}
