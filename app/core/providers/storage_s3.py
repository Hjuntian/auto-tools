import hashlib
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

from app.core.providers.http_client import ProviderError


class LocalOnlyStorage:
    def upload(self, image: Path):
        return ""


class S3CompatibleStorage:
    def __init__(self, config, credentials, client=None, http_client=None):
        if not config.bucket or not config.endpoint_url or not config.public_base_url:
            raise ProviderError("请填写 S3 Endpoint、Bucket 和公网 HTTPS 域名")
        url = urlsplit(config.public_base_url)
        if url.scheme != "https" or not url.netloc or url.username or url.query:
            raise ProviderError("公网图床域名必须为不带凭据与查询参数的 HTTPS URL")
        if not credentials.get("access_key") or not credentials.get("secret_key"):
            raise ProviderError("请填写图床 Access Key 和 Secret Key")
        self.config = config
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("s3", endpoint_url=config.endpoint_url, region_name=config.region,
                aws_access_key_id=credentials["access_key"], aws_secret_access_key=credentials["secret_key"],
                config=Config(connect_timeout=15, read_timeout=30, retries={"max_attempts": 3}))
        self.client = client
        self.http = http_client or httpx.Client(timeout=30, follow_redirects=True)

    def upload(self, image: Path):
        key = self.config.prefix.strip("/") + "/" + hashlib.sha256(image.read_bytes()).hexdigest() + ".jpg"
        try:
            self.client.upload_file(str(image), self.config.bucket, key, ExtraArgs={"ContentType": "image/jpeg", "CacheControl": "public,max-age=31536000,immutable"})
        except Exception:
            raise ProviderError("图床上传失败：检查 Bucket、密钥与写入权限") from None
        url = self.config.public_base_url.rstrip("/") + "/" + quote(key, safe="/")
        try:
            response = self.http.get(url, headers={"Range": "bytes=0-63"})
            if response.status_code not in (200, 206) or not response.headers.get("content-type", "").startswith("image/"):
                raise ProviderError("上传成功但公网图片无法访问，请检查公开读权限与域名映射")
        except httpx.HTTPError:
            raise ProviderError("图床公网域名无法连接") from None
        return url

    def test_connection(self):
        try: self.client.head_bucket(Bucket=self.config.bucket)
        except Exception: raise ProviderError("S3 鉴权失败或 Bucket 无访问权限") from None
        return "S3 Bucket 连接成功；公开读与写入权限将在实际上传时校验"
