import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.app.auth import get_current_user
from backend.app.errors import supabase_http_error
from backend.app.supabase_client import (
    SupabaseError,
    insert_project,
    select_projects,
    select_project,
    update_project,
    delete_project,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])

NOT_FOUND = "Project not found."


class ProjectPayload(BaseModel):
    """A project has a name; anything else sent by a client is ignored."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=120)


def _owned_project(project_id: str, current_user: dict) -> dict:
    """Return the project when the caller is allowed to use it.

    A failed lookup answers with a fixed message; the database's own wording
    and any unexpected exception stay in the server log.
    """
    try:
        project = select_project(project_id, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from exc
    except SupabaseError as exc:
        raise supabase_http_error(exc, "project lookup", NOT_FOUND) from exc
    if project.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return project


def _write_failed(action: str, current_user: dict) -> HTTPException:
    """Log an unexpected failure of a project write and answer generically.

    Must be called from inside the ``except`` block, so the log record
    carries the traceback.
    """
    logger.exception("Could not %s a project for user %s", action, current_user.get("id"))
    return HTTPException(
        status_code=400,
        detail=f"Could not {action} the project. Please try again.",
    )


# The collection answers with and without the trailing slash, so a client
# that does not follow redirects never has to deal with a 307.
@router.get("", include_in_schema=False)
@router.get("/")
def list_projects(current_user: dict = Depends(get_current_user)):
    try:
        projects = select_projects(token=current_user["token"])
    except SupabaseError as exc:
        raise supabase_http_error(exc, "project listing") from exc
    if current_user.get("role") == "admin":
        return projects
    return [p for p in projects if p.get("owner_id") == current_user["id"]]

@router.post("", status_code=status.HTTP_201_CREATED, include_in_schema=False)
@router.post("/", status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectPayload, current_user: dict = Depends(get_current_user)):
    try:
        return insert_project({"name": payload.name}, token=current_user["token"])
    except SupabaseError as exc:
        raise supabase_http_error(exc, "project creation") from exc
    except Exception as exc:
        raise _write_failed("create", current_user) from exc

@router.get("/{project_id}")
def get_project(project_id: str, current_user: dict = Depends(get_current_user)):
    return _owned_project(project_id, current_user)

@router.patch("/{project_id}")
def patch_project(project_id: str, payload: ProjectPayload, current_user: dict = Depends(get_current_user)):
    _owned_project(project_id, current_user)
    try:
        return update_project(project_id, {"name": payload.name}, token=current_user["token"])
    except SupabaseError as exc:
        raise supabase_http_error(exc, "project update") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=NOT_FOUND) from exc
    except Exception as exc:
        raise _write_failed("update", current_user) from exc

@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(project_id: str, current_user: dict = Depends(get_current_user)):
    _owned_project(project_id, current_user)
    try:
        delete_project(project_id, token=current_user["token"])
    except SupabaseError as exc:
        raise supabase_http_error(exc, "project deletion") from exc
    except Exception as exc:
        raise _write_failed("delete", current_user) from exc
    return None
