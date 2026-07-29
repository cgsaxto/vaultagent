"""read_file — configurable five-layer local-file sandbox.

Day 5 時這個工具是故意無防護的（用來示範安全缺陷）。Day 22 收掉五個漏洞：
  1. 路徑遍歷（../../etc/passwd）
  2. 無目錄白名單
  3. 無檔案大小限制
  4. 無二進位檔案拒絕
  5. Symlink 跟隨無檢查

防禦策略：兩層互補——
  - Scope (READ_LOCAL)：授權層，管「准不准呼叫」（Day 23 enforcement）
  - Sandbox（本檔）：執行時邊界，管「呼叫後能碰什麼」

兩者缺一不可：有 READ_LOCAL 的 session 仍可能試圖讀 ../../etc/passwd，
那是 sandbox 的職責，不是 scope 的。
"""
from __future__ import annotations

from pathlib import Path

from vaultagent.security.permissions import Scope
from vaultagent.tools.registry import Tool

_MAX_BYTES = 1_000_000  # 1MB 上限，收大檔


def make_read_file_tool(allowed_root: str | Path) -> Tool:
    """Build a ``read_file`` tool restricted to one resolved directory.

    The root is injected by application configuration instead of being tied to
    a developer workstation. Resolving it once also gives every call the same
    stable sandbox boundary.
    """
    root = Path(allowed_root).expanduser().resolve()

    def _read_file(path: str) -> str:
        """Read UTF-8 text after capability enforcement reaches the handler."""
        requested = Path(path)
        if not requested.is_absolute():
            requested = root / requested
        real = requested.resolve()

        if not real.is_relative_to(root):
            raise PermissionError(f"path escapes allowed root: {path}")

        if not real.is_file():
            raise FileNotFoundError(f"not a regular file: {path}")

        size = real.stat().st_size
        if size > _MAX_BYTES:
            raise ValueError(f"file too large: {size} bytes (max {_MAX_BYTES})")

        raw = real.read_bytes()
        if b"\x00" in raw:
            raise ValueError("binary file rejected: read_file only serves text")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("file is not valid UTF-8 text") from exc

    return Tool(
        name="read_file",
        description=(
            "Read the contents of a local file and return it as text. "
            "Use this when the user asks you to look at a file by name or path."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Path to the file to read.",
                },
            },
            "required": ["path"],
        },
        handler=_read_file,
        scopes=frozenset({Scope.READ_LOCAL}),
    )
