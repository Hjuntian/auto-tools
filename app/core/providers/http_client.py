import time

import httpx


class ProviderError(RuntimeError):
    pass


def request_json(client: httpx.Client, method: str, url: str, **kwargs):
    for attempt in range(3):
        try:
            response = client.request(method, url, **kwargs)
            if response.status_code in (408, 429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(.5 * 2**attempt)
                continue
            if response.status_code in (401, 403):
                raise ProviderError("鉴权失败：检查 API Key、Client ID 与访问权限")
            if response.status_code == 404:
                raise ProviderError("接口或模型不存在：检查 Base URL、Model/Endpoint")
            if not response.is_success:
                raise ProviderError(f"服务请求失败 HTTP {response.status_code}，请检查模型参数与服务控制台")
            return response.json()
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt == 2: raise ProviderError("网络连接失败或超时：检查网络与服务地址") from None
            time.sleep(.5 * 2**attempt)
    raise ProviderError("服务暂不可用")
