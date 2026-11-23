"""响应包装中间件：将 2xx JSON 响应统一包装为 {code, message, data} 格式"""

import json
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse

# 跳过包装的路径
SKIP_PATHS = {"/api/events", "/docs", "/openapi.json", "/redoc"}


class ResponseWrapperMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # 跳过特殊路径
        if request.url.path in SKIP_PATHS:
            return response

        # 跳过非 JSON 响应（文件下载、SSE 等）
        content_type = response.headers.get("content-type", "")
        if "application/json" not in content_type:
            return response

        # 跳过 StreamingResponse（文件下载）
        if isinstance(response, StreamingResponse) and "application/json" not in content_type:
            return response

        # 只包装 2xx 响应（错误响应已由异常处理器包装）
        if not (200 <= response.status_code < 300):
            return response

        # 读取原始 body
        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        try:
            original_data = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return Response(content=body, status_code=response.status_code,
                          headers=dict(response.headers), media_type=response.media_type)

        # 如果已经是标准格式，不重复包装
        if isinstance(original_data, dict) and "code" in original_data and "data" in original_data:
            return Response(content=body, status_code=response.status_code,
                          headers=dict(response.headers), media_type=response.media_type)

        wrapped = {"code": 0, "message": "success", "data": original_data}
        wrapped_body = json.dumps(wrapped, ensure_ascii=False).encode("utf-8")

        # 构建新 headers，更新 content-length 以匹配包装后的 body
        new_headers = {k: v for k, v in response.headers.items()
                       if k.lower() != "content-length"}
        new_headers["content-length"] = str(len(wrapped_body))

        return Response(
            content=wrapped_body,
            status_code=response.status_code,
            headers=new_headers,
            media_type="application/json",
        )
