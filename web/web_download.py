from pathlib import Path
from fastapi import HTTPException
from fastapi.responses import FileResponse

def browser_download(path, filename):
    source = Path(path)
    if not source.is_file():
        raise HTTPException(404, "File unavailable")
    return FileResponse(
        path=source,
        filename=filename,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
