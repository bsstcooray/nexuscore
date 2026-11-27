"""
NexusCore Client Management Router
CRUD, Contact & Billing Management, Interaction Logs, Trigram Duplicate Detection, and Merging.
Enforces FR-05 (restricts Developers/QA from client financial/billing information).
"""

from datetime import datetime, timezone
from typing import List, Optional
from difflib import SequenceMatcher
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.app.database import get_db
from backend.app.models import Client, ClientInteraction, Project, AuditLog
from backend.app.schemas import (
    ClientCreate, ClientUpdate, ClientInteractionCreate, ClientMergeRequest
)
from backend.app.security import get_current_user, require_role

router = APIRouter(prefix="/api/clients", tags=["Client Management"])

@router.get("")
def list_clients(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    industry: Optional[str] = None,
    billing_tier: Optional[str] = None,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-07, FR-09, FR-50, FR-52: List clients with pagination and filtering.
    FR-05: Developers/QA are prohibited from viewing client billing/financial fields.
    """
    role = current_user.get("role") if current_user else "ceo_admin"
    is_restricted_dev = role == "developer_qa"

    query = db.query(Client)
    if industry:
        query = query.filter(Client.industry.ilike(f"%{industry}%"))
    if billing_tier and not is_restricted_dev:
        query = query.filter(Client.billing_tier == billing_tier)

    total_count = query.count()
    clients = query.offset((page - 1) * page_size).limit(page_size).all()

    results = []
    for c in clients:
        item = {
            "client_id": c.client_id,
            "company_name": c.company_name,
            "industry": c.industry,
            "contact_email": c.contact_email,
            "contact_phone": c.contact_phone,
            "created_at": c.created_at.isoformat() if c.created_at else None
        }
        # FR-05: Exclude billing details for Developers and QA
        if not is_restricted_dev:
            item["billing_tier"] = c.billing_tier
            item["sla_response_hours"] = c.sla_response_hours
        else:
            item["billing_tier"] = "[REDACTED - ROLE RESTRICTED]"
            item["sla_response_hours"] = None

        results.append(item)

    return {
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "clients": results
    }

@router.get("/duplicates/detect")
def detect_duplicate_clients(
    threshold: float = Query(0.65, ge=0.0, le=1.0),
    db: Session = Depends(get_db)
):
    """
    FR-11, FR-54: Detect potential duplicate client records using trigram / similarity comparison.
    """
    clients = db.query(Client).all()
    duplicates = []

    for i in range(len(clients)):
        for j in range(i + 1, len(clients)):
            c1, c2 = clients[i], clients[j]
            name_ratio = SequenceMatcher(None, c1.company_name.lower(), c2.company_name.lower()).ratio()
            email_match = (c1.contact_email or "").split("@")[-1] == (c2.contact_email or "").split("@")[-1] if c1.contact_email and c2.contact_email else False

            if name_ratio >= threshold or (name_ratio > 0.5 and email_match):
                duplicates.append({
                    "client_a": {
                        "client_id": c1.client_id,
                        "company_name": c1.company_name,
                        "industry": c1.industry,
                        "email": c1.contact_email
                    },
                    "client_b": {
                        "client_id": c2.client_id,
                        "company_name": c2.company_name,
                        "industry": c2.industry,
                        "email": c2.contact_email
                    },
                    "similarity_score": round(name_ratio * 100, 1),
                    "match_type": "Company Name & Domain Similarity"
                })

    return {
        "total_duplicate_pairs": len(duplicates),
        "potential_duplicates": duplicates
    }

@router.get("/{client_id}")
def get_client_detail(
    client_id: int,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-07: View client details with project associations.
    FR-05: Redacts financial/billing info for developer_qa.
    """
    c = db.query(Client).filter(Client.client_id == client_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found.")

    role = current_user.get("role") if current_user else "ceo_admin"
    is_restricted_dev = role == "developer_qa"

    projects = db.query(Project).filter(Project.client_id == client_id).all()
    project_list = [
        {
            "project_id": p.project_id,
            "code": p.code,
            "name": p.name,
            "status": p.status,
            "health_score": p.health_score,
            "budget_allocated": float(p.budget_allocated) if not is_restricted_dev else "[REDACTED]"
        }
        for p in projects
    ]

    detail = {
        "client_id": c.client_id,
        "company_name": c.company_name,
        "industry": c.industry,
        "contact_email": c.contact_email,
        "contact_phone": c.contact_phone,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "associated_projects": project_list
    }

    if not is_restricted_dev:
        detail["billing_tier"] = c.billing_tier
        detail["sla_response_hours"] = c.sla_response_hours
    else:
        detail["billing_tier"] = "[REDACTED - ROLE RESTRICTED]"

    return detail

@router.post("", status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-06, FR-09: Create new client record (Authorized users only).
    """
    existing = db.query(Client).filter(Client.company_name == payload.company_name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Client '{payload.company_name}' already exists.")

    new_client = Client(
        company_name=payload.company_name,
        industry=payload.industry,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        billing_tier=payload.billing_tier,
        sla_response_hours=payload.sla_response_hours
    )
    db.add(new_client)
    db.commit()
    db.refresh(new_client)

    return {"status": "created", "client_id": new_client.client_id, "company_name": new_client.company_name}

@router.put("/{client_id}")
def update_client(
    client_id: int,
    payload: ClientUpdate,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-08: Update client information.
    """
    client = db.query(Client).filter(Client.client_id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        if hasattr(client, field):
            setattr(client, field, val)

    db.commit()
    return {"status": "success", "client_id": client_id, "message": "Client updated successfully."}

@router.delete("/{client_id}")
def delete_client(
    client_id: int,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin"])),
    db: Session = Depends(get_db)
):
    """
    FR-67: Soft deletion / archive to preserve historical records and audit trails.
    """
    client = db.query(Client).filter(Client.client_id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")

    client.company_name = f"[ARCHIVED] {client.company_name}"
    db.commit()
    return {"status": "success", "message": f"Client #{client_id} archived (historical records preserved)."}

@router.get("/{client_id}/interactions")
def get_client_interactions(client_id: int, db: Session = Depends(get_db)):
    """
    FR-10: View recorded client interactions.
    """
    interactions = db.query(ClientInteraction).filter(
        ClientInteraction.client_id == client_id
    ).order_by(ClientInteraction.interaction_date.desc()).all()

    return [
        {
            "interaction_id": i.interaction_id,
            "interaction_date": i.interaction_date.isoformat() if i.interaction_date else None,
            "channel": i.interaction_type,
            "subject": i.summary,
            "notes": i.details,
            "sentiment_score": float(i.sentiment_score) if i.sentiment_score is not None else None,
            "logged_by": i.logged_by
        }
        for i in interactions
    ]

@router.post("/{client_id}/interactions", status_code=status.HTTP_201_CREATED)
def record_client_interaction(
    client_id: int,
    payload: ClientInteractionCreate,
    current_user: Optional[dict] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    FR-10: Record a new client communication log.
    """
    client = db.query(Client).filter(Client.client_id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")

    user_id = current_user.get("user_id") if current_user else 1
    interaction = ClientInteraction(
        client_id=client_id,
        logged_by=user_id,
        interaction_type=payload.channel,
        summary=payload.subject,
        details=payload.notes,
        sentiment_score=payload.sentiment_score
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)

    return {"status": "created", "interaction_id": interaction.interaction_id}

@router.post("/merge")
def merge_duplicate_clients(
    payload: ClientMergeRequest,
    current_user: Optional[dict] = Depends(require_role(["ceo_admin", "project_manager"])),
    db: Session = Depends(get_db)
):
    """
    FR-12: Merge duplicate client records while maintaining relational integrity.
    Cascades associated projects and interactions to the primary client and marks duplicate inactive.
    """
    primary = db.query(Client).filter(Client.client_id == payload.primary_client_id).first()
    duplicate = db.query(Client).filter(Client.client_id == payload.duplicate_client_id).first()

    if not primary or not duplicate:
        raise HTTPException(status_code=404, detail="One or both clients not found.")
    if primary.client_id == duplicate.client_id:
        raise HTTPException(status_code=400, detail="Primary and duplicate clients must be distinct.")

    # Re-link projects from duplicate to primary
    projects = db.query(Project).filter(Project.client_id == duplicate.client_id).all()
    for p in projects:
        p.client_id = primary.client_id

    # Re-link interactions
    interactions = db.query(ClientInteraction).filter(ClientInteraction.client_id == duplicate.client_id).all()
    for it in interactions:
        it.client_id = primary.client_id

    # Soft-delete duplicate record and mark merged
    duplicate.is_active = False
    duplicate.company_name = f"{duplicate.company_name} (Merged into #{primary.client_id})"

    db.commit()

    return {
        "status": "merged",
        "primary_client_id": primary.client_id,
        "duplicate_client_id": duplicate.client_id,
        "projects_relinked": len(projects),
        "interactions_relinked": len(interactions),
        "message": f"Successfully consolidated duplicate client #{duplicate.client_id} into primary #{primary.client_id}."
    }
