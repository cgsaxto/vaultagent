"""Streaming version — see tokens arrive in real time."""
from anthropic import Anthropic
from vaultagent.config import settings

client = Anthropic(
    api_key=settings.anthropic_api_key.get_secret_value(),
    base_url="https://api.lingshi.chat"
)

with client.messages.stream(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "用一段話解釋什麼是 prompt injection。"}
    ],
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)

print()  # 結尾換行

# Stream 結束後可以拿到完整 message metadata
final_message = stream.get_final_message()
print(f"\n--- usage: input={final_message.usage.input_tokens}, output={final_message.usage.output_tokens}")
