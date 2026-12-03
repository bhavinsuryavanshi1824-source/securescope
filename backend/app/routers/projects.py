from fastapi import APIRouter, Depends, HTTPException, status
from backend.app.auth import get_current_user
from backend.app.supabase_client import insert_project, select_projects, select_project, update_project, delete_project

router = APIRouter(prefix="/api/projects", tags=["projects"])

@router.get("/")
def list_projects(current_user: dict = Depends(get_current_user)):
    projects = select_projects(token=current_user["token"])
    if current_user.get("role") == "admin":
        return projects
    return [p for p in projects if p.get("owner_id") == current_user["id"]]

@router.post("/", status_code=status.HTTP_201_CREATED)
def create_project(payload: dict, current_user: dict = Depends(get_current_user)):
    try:
        return insert_project(payload, token=current_user["token"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/{project_id}")
def get_project(project_id: str, current_user: dict = Depends(get_current_user)):
    try:
        project = select_project(project_id, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if project.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return project

@router.patch("/{project_id}")
def patch_project(project_id: str, payload: dict, current_user: dict = Depends(get_current_user)):
    try:
        project = select_project(project_id, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if project.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        return update_project(project_id, payload, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(project_id: str, current_user: dict = Depends(get_current_user)):
    try:
        project = select_project(project_id, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if project.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        delete_project(project_id, token=current_user["token"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return None
