"""VaultAgent CLI。"""
import asyncio
from pathlib import Path

import typer

from vaultagent.db.engine import build_engine, build_sessionmaker
from vaultagent.rag.ingest import ingest_file

app = typer.Typer()


@app.command()
def ingest(file: Path) -> None:
    """把一個檔案灌進 documents 表（chunk → embed → 寫入）。"""
    if not file.exists():
        typer.echo(f"檔案不存在: {file}", err=True)
        raise typer.Exit(code=1)

    async def _run() -> int:
        engine = build_engine()
        try:
            session_maker = build_sessionmaker(engine)
            async with session_maker() as session:
                return await ingest_file(session, file)
        finally:
            await engine.dispose()

    count = asyncio.run(_run())
    typer.echo(f"✅ 已寫入 {count} 個 chunk（來源: {file.name}）")


if __name__ == "__main__":
    app()
