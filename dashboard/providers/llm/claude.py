"""
Claude LLM Provider 实现
"""
import re
from typing import List, Dict, Any, AsyncIterator, Optional
import httpx

from core.llm.base import THINKING_HEADROOM, LLMProvider, LLMConfig, LLMResponse, exact_dumps, exact_loads
from .error_utils import format_httpx_error

_VERSION = re.compile(r'claude-(?:opus|sonnet|haiku|fable|mythos)-(\d+)(?:[-.](\d{1,2}))?(?!\d)')


def fixed_sampling(model: str) -> bool:
    """Whether ``model`` is Claude 4.7 or later: it answers 400 to any temperature but the default and may think first."""
    version = _VERSION.search((model or '').lower())
    return bool(version) and (int(version[1]), int(version[2] or 0)) >= (4, 7)


class ClaudeProvider(LLMProvider):
    """Anthropic Claude Provider"""

    DEFAULT_BASE_URL = "https://api.anthropic.com/v1"

    def __init__(self, config: LLMConfig, custom_headers: Optional[Dict[str, str]] = None):
        super().__init__(config)
        self.base_url = config.base_url or self.DEFAULT_BASE_URL
        self.custom_headers = custom_headers
        self.display_name = "Claude"

    @property
    def name(self) -> str:
        return getattr(self, "display_name", "Claude")

    def _post_headers(self) -> Dict[str, str]:
        """The headers of a JSON body sent as bytes (``exact_dumps``): a content type is always given."""
        headers = dict(self._get_headers())
        if not any(name.lower() == "content-type" for name in headers):
            headers["content-type"] = "application/json"
        return headers

    def _get_headers(self) -> Dict[str, str]:
        # 如果有自定义 headers，使用自定义的（用于第三方 API 代理）
        if self.custom_headers:
            return self.custom_headers
        # 否则使用标准 Anthropic 格式
        return {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

    def _convert_messages(self, messages: List[Dict[str, str]]) -> tuple:
        """转换消息格式，分离 system 消息"""
        system_content = ""
        converted = []

        for msg in messages:
            if msg["role"] == "system":
                system_content = msg["content"]
            else:
                converted.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })

        return system_content, converted

    def _limits(self, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Model, output limit and, where the model takes one, temperature.

        For a gateway that serves another model over this interface: ``max_tokens=None`` leaves the limit to it, and
        ``reasoning_effort`` asks the model to think that hard (it then takes no temperature)."""
        model = kwargs.get("model", self.config.model)
        limits = {"model": model}
        limit = kwargs.get("max_tokens", self.config.max_tokens)
        if limit is not None:
            limits["max_tokens"] = limit + (THINKING_HEADROOM if fixed_sampling(model) else 0)
        if kwargs.get("reasoning_effort"):
            limits["thinking"] = {"type": "enabled"}
            limits["output_config"] = {"effort": kwargs["reasoning_effort"]}
        elif not fixed_sampling(model) and ("temperature" in kwargs or self.config.temperature):
            limits["temperature"] = kwargs.get("temperature", self.config.temperature)
        return limits

    async def chat(
        self,
        messages: List[Dict[str, str]],
        **kwargs
    ) -> LLMResponse:
        system_content, converted_messages = self._convert_messages(messages)

        payload = {
            **self._limits(kwargs),
            "messages": converted_messages
        }

        if system_content:
            payload["system"] = system_content

        # 添加工具定义
        if "tools" in kwargs and kwargs["tools"]:
            payload["tools"] = kwargs["tools"]

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout, trust_env=False) as client:
                response = await client.post(
                    f"{self.base_url}/messages",
                    headers=self._post_headers(),
                    content=exact_dumps(payload).encode("utf-8")
                )
                response.raise_for_status()
                data = exact_loads(response.text)   # tool-call numbers exactly (core.llm.base)
        except Exception as e:
            raise RuntimeError(format_httpx_error(self.name, e)) from e

        # 处理响应内容
        content_text = ""
        tool_calls = []

        for block in data.get("content", []):
            if block.get("type") == "text":
                content_text += block.get("text", "")
            elif block.get("type") == "tool_use":
                tool_calls.append({
                    "id": block.get("id"),
                    "name": block.get("name"),
                    "input": block.get("input", {})
                })

        return LLMResponse(
            content=content_text,
            model=data["model"],
            usage={
                "prompt_tokens": data["usage"]["input_tokens"],
                "completion_tokens": data["usage"]["output_tokens"],
                **({"thinking_block": any(b.get("type") == "thinking" for b in data["content"])}
                   if kwargs.get("reasoning_effort") else {})
            },
            finish_reason=data["stop_reason"],
            stop_reason=data["stop_reason"],
            tool_calls=tool_calls if tool_calls else None
        )

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        **kwargs
    ) -> AsyncIterator[str]:
        system_content, converted_messages = self._convert_messages(messages)

        payload = {
            **self._limits(kwargs),
            "messages": converted_messages,
            "stream": True
        }

        if system_content:
            payload["system"] = system_content

        # 添加工具定义
        if "tools" in kwargs and kwargs["tools"]:
            payload["tools"] = kwargs["tools"]

        tool_calls = []
        current_tool_input_json = ""  # 累积工具输入 JSON 片段
        stop_reason = None

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout, trust_env=False) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/messages",
                    headers=self._post_headers(),
                    content=exact_dumps(payload).encode("utf-8")
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line.startswith("data:"):
                            data_str = line[5:].lstrip()
                            if data_str.strip() == "[DONE]":
                                break
                            try:
                                import json
                                data = exact_loads(data_str)
                                event_type = data.get("type")

                                # 处理工具调用开始
                                if event_type == "content_block_start":
                                    block = data.get("content_block", {})
                                    if block.get("type") == "tool_use":
                                        current_tool_input_json = ""
                                        tool_calls.append({
                                            "id": block.get("id"),
                                            "name": block.get("name"),
                                            "input": {}
                                        })

                                # 处理内容增量
                                elif event_type == "content_block_delta":
                                    delta = data.get("delta", {})
                                    delta_type = delta.get("type")
                                    if delta_type == "text_delta" and "text" in delta:
                                        yield delta["text"]
                                    elif delta_type == "input_json_delta" and tool_calls:
                                        current_tool_input_json += delta.get("partial_json", "")

                                # 处理内容块结束（解析累积的工具 JSON）
                                elif event_type == "content_block_stop":
                                    if current_tool_input_json and tool_calls:
                                        try:
                                            tool_calls[-1]["input"] = exact_loads(current_tool_input_json)
                                        except json.JSONDecodeError as e:
                                            print(f"[Stream] 工具输入 JSON 解析失败: {e}")
                                        current_tool_input_json = ""

                                # 处理消息完成
                                elif event_type == "message_delta":
                                    delta = data.get("delta", {})
                                    if "stop_reason" in delta:
                                        stop_reason = delta["stop_reason"]

                            except Exception as e:
                                print(f"[Stream] 解析错误: {e}")
                                continue
        except Exception as e:
            raise RuntimeError(format_httpx_error(self.name, e)) from e

        # 如果有工具调用，返回元数据
        if tool_calls or stop_reason:
            yield {"stop_reason": stop_reason, "tool_calls": tool_calls}
