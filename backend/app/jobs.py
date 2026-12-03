
from fastapi import APIRouter, Depends, HTTPException, status
from .auth import get_current_user
from .config import get_connection
from .supabase_client import insert_job, select_jobs, update_job, delete_job

router = APIRouter(prefix="/jobs", tags=["jobs"])

# Create a job
@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_job(payload: dict, current_user: dict = Depends(get_current_user)):
    """Create a new job associated with a scan. Returns the created job dict."""
    return insert_job(payload, token=current_user["token"])

# List jobs
@router.get("/", response_model=list[dict])
def list_jobs(current_user: dict = Depends(get_current_user)):
    jobs = select_jobs(token=current_user["token"])
    if current_user.get("role") == "admin":
        return jobs
    # filter to owner
    return [j for j in jobs if j.get("owner_id") == current_user["id"]]

# Retrieve a specific job
@router.get("/{job_id}", response_model=dict)
def get_job(job_id: int, current_user: dict = Depends(get_current_user)):
    jobs = select_jobs(token=current_user["token"])
    job = next((j for j in jobs if int(j.get("id")) == job_id), None)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if current_user.get("role") != "admin" and job.get("owner_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this job")
    return job

# Update a job
@router.patch("/{job_id}", response_model=dict)
def patch_job(job_id: int, payload: dict, current_user: dict = Depends(get_current_user)):
    # Ensure ownership
    jobs = select_jobs(token=current_user["token"])
    job = next((j for j in jobs if int(j.get("id")) == job_id), None)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if current_user.get("role") != "admin" and job.get("owner_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized to modify this job")
    return update_job(str(job_id), payload, token=current_user["token"])

# Delete a job
@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job_endpoint(job_id: int, current_user: dict = Depends(get_current_user)):
    jobs = select_jobs(token=current_user["token"])
    job = next((j for j in jobs if int(j.get("id")) == job_id), None)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if current_user.get("role") != "admin" and job.get("owner_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized to delete this job")
    delete_job(str(job_id), token=current_user["token"])
    return None

# Simple job status endpoint using the scans table status column (if exists)
@router.get("/status/{job_id}", response_model=dict)
def get_job_status(job_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    row = conn.execute("SELECT status, owner_id FROM scans WHERE id = ?", (job_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    if current_user.get("role") != "admin" and row["owner_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this job")
    return {"job_id": job_id, "status": row["status"]}

