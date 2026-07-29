"""First Claude API call — sanity check.

Verifies the API key works and we understand the basic message format.
"""
from anthropic import Anthropic
from vaultagent.config import settings

# Pass the actual key string (SecretStr → .get_secret_value())
client = Anthropic(
    api_key=settings.anthropic_api_key.get_secret_value(),
    base_url="https://api.lingshi.chat"
)

response = client.messages.create(
    model="claude-sonnet-4-5",   # 我們的主推理模型
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "你好,用一句話介紹你自己。"}
    ],
)

print(response.content[0].text)
print(f"\n--- usage: input={response.usage.input_tokens}, output={response.usage.output_tokens}")
