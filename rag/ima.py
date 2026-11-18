import json
import subprocess

from .config import IMA_API


class ImaError(RuntimeError):
    pass


def call_ima(api_path, body, timeout=180):
    if not IMA_API.exists():
        raise ImaError(f"IMA API 脚本不存在: {IMA_API}")
    result = subprocess.run(
        ["node", str(IMA_API), api_path, json.dumps(body, ensure_ascii=False)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        raise ImaError(message or f"IMA API 调用失败: {api_path}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ImaError(f"IMA API 返回非 JSON: {result.stdout[:300]}") from exc
    if payload.get("code") != 0:
        raise ImaError(payload.get("msg") or f"IMA API 业务错误: {api_path}")
    return payload["data"]


def find_knowledge_base(name):
    data = call_ima(
        "openapi/wiki/v1/search_knowledge_base",
        {"query": name, "cursor": "", "limit": 20},
    )
    for item in data.get("info_list", []):
        if item.get("kb_name") == name:
            return item
    raise ImaError(f"未找到知识库: {name}")


def list_knowledge(kb_id, folder_id=None):
    body = {"knowledge_base_id": kb_id, "cursor": "", "limit": 50}
    if folder_id:
        body["folder_id"] = folder_id
    return call_ima("openapi/wiki/v1/get_knowledge_list", body).get("knowledge_list", [])


def media_info(media_id):
    data = call_ima("openapi/wiki/v1/get_media_info", {"media_id": media_id})
    return data["url_info"]
