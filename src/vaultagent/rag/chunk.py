"""把長文切成固定大小、帶 overlap 的 chunk。

用 tiktoken 數 token（不是字元/單字）——embedding 模型的真實單位是 token，
用 token 切才不會出現「某個 chunk 實際 token 數爆掉」的意外。
"""
import tiktoken

CHUNK_SIZE = 500      # 每個 chunk 的目標 token 數
CHUNK_OVERLAP = 50    # 相鄰 chunk 重疊的 token 數（避免切在句子中間丟失語意連接）

# cl100k_base 是通用 tokenizer；這裡只用它「數 token」當切分依據，
# 跟 Gemini 實際 tokenizer 不完全一致，但作為切分尺度足夠穩定。
_encoder = tiktoken.get_encoding("cl100k_base")


def chunk_text(text: str) -> list[str]:
    """固定大小 + overlap 切分。回傳 chunk 字串列表。

    步進 = CHUNK_SIZE - CHUNK_OVERLAP，所以相鄰 chunk 會重疊 CHUNK_OVERLAP 個 token。
    """
    tokens = _encoder.encode(text)
    if not tokens:
        return []

    step = CHUNK_SIZE - CHUNK_OVERLAP   # 450
    chunks: list[str] = []
    for start in range(0, len(tokens), step):
        window = tokens[start : start + CHUNK_SIZE]
        chunks.append(_encoder.decode(window))
        if start + CHUNK_SIZE >= len(tokens):
            break   # 最後一塊已涵蓋到尾端，不要再多繞一圈產生重複尾塊
    return chunks
