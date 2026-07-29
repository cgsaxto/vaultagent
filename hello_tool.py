"""Tool use sanity check — observe how Claude emits tool_use blocks.

We don't actually execute the tool — just see what Claude returns.
This is the foundation for the Agent loop in Day 4.
"""
from anthropic import Anthropic
from vaultagent.config import settings

client = Anthropic(
    api_key=settings.anthropic_api_key.get_secret_value(),
    base_url="https://api.lingshi.chat"
)

# Tool schema — Anthropic 規定的格式
weather_tool = {
    "name": "get_weather",
    "description": "Get the current weather for a given city.",
    "input_schema": {
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "City name, e.g. 'Taipei', 'Tokyo'",
            },
        },
        "required": ["city"],
    },
}

response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    tools=[weather_tool],
    messages=[
        {"role": "user", "content": "東京現在天氣怎麼樣?"}
    ],
)

print(f"stop_reason: {response.stop_reason}")
print(f"content blocks count: {len(response.content)}")
print()

for i, block in enumerate(response.content):
    print(f"--- block {i} ---")
    print(f"  type: {block.type}")
    if block.type == "text":
        print(f"  text: {block.text}")
    elif block.type == "tool_use":
        print(f"  tool name: {block.name}")
        print(f"  tool_use_id: {block.id}")
        print(f"  input: {block.input}")
