from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
import os

router = APIRouter(prefix="/api/files", tags=["files"])

# Base data directory
BASE_DATA_DIR = Path("data")

@router.get("/{file_path:path}")
async def serve_file(file_path: str):
    """
    Serve files from the data directory (handwriting baselines and course uploads)
    """
    try:
        # Construct the full file path
        full_path = BASE_DATA_DIR / file_path
        
        # Security check: ensure the path is within the data directory
        if not full_path.resolve().is_relative_to(BASE_DATA_DIR.resolve()):
            raise HTTPException(status_code=403, detail="Access denied")
        
        # Check if file exists
        if not full_path.exists() or not full_path.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        
        # Determine media type based on file extension
        ext = full_path.suffix.lower()
        media_types = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.bmp': 'image/bmp',
            '.webp': 'image/webp',
            '.pdf': 'application/pdf',
            '.txt': 'text/plain',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }
        media_type = media_types.get(ext, 'application/octet-stream')
        
        return FileResponse(
            path=str(full_path),
            media_type=media_type,
            filename=full_path.name
        )
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error serving file: {str(e)}")
