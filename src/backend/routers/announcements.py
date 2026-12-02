"""
Endpoints for managing announcements shown in the site banner
"""

from datetime import date
from typing import Dict, Any, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..database import announcements_collection
from .auth import get_current_teacher

router = APIRouter(
    prefix="/announcements",
    tags=["announcements"]
)


class AnnouncementInput(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    start_date: Optional[date] = None
    expiration_date: date

    @model_validator(mode="after")
    def validate_dates(self):
        self.message = self.message.strip()
        if not self.message:
            raise ValueError("message must not be blank")
        if self.start_date and self.start_date > self.expiration_date:
            raise ValueError("start_date must be on or before expiration_date")
        return self


def _parse_id(announcement_id: str) -> ObjectId:
    try:
        return ObjectId(announcement_id)
    except InvalidId:
        raise HTTPException(status_code=404, detail="Announcement not found")


def _status(doc: Dict[str, Any], today: str) -> str:
    # ISO dates (YYYY-MM-DD) compare correctly as strings
    if doc["expiration_date"] < today:
        return "expired"
    if doc.get("start_date") and doc["start_date"] > today:
        return "scheduled"
    return "active"


def _serialize(doc: Dict[str, Any], today: str) -> Dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "message": doc["message"],
        "start_date": doc.get("start_date"),
        "expiration_date": doc["expiration_date"],
        "status": _status(doc, today)
    }


@router.get("", response_model=List[Dict[str, Any]])
def get_announcements(active_only: bool = False) -> List[Dict[str, Any]]:
    """
    Get announcements sorted by expiration date.

    - active_only: Only return announcements that are currently visible
    """
    today = date.today().isoformat()
    query: Dict[str, Any] = {}

    if active_only:
        query = {
            "expiration_date": {"$gte": today},
            "$or": [{"start_date": None}, {"start_date": {"$lte": today}}]
        }

    documents = announcements_collection.find(query).sort("expiration_date", 1)
    return [_serialize(doc, today) for doc in documents]


@router.post("", response_model=Dict[str, Any])
def create_announcement(
    announcement: AnnouncementInput,
    teacher: Dict[str, Any] = Depends(get_current_teacher)
) -> Dict[str, Any]:
    """Create an announcement - requires teacher authentication"""
    result = announcements_collection.insert_one({
        "message": announcement.message,
        "start_date": announcement.start_date.isoformat() if announcement.start_date else None,
        "expiration_date": announcement.expiration_date.isoformat()
    })

    today = date.today().isoformat()
    doc = announcements_collection.find_one({"_id": result.inserted_id})
    return _serialize(doc, today)


@router.put("/{announcement_id}", response_model=Dict[str, Any])
def update_announcement(
    announcement_id: str,
    announcement: AnnouncementInput,
    teacher: Dict[str, Any] = Depends(get_current_teacher)
) -> Dict[str, Any]:
    """Update an announcement - requires teacher authentication"""
    object_id = _parse_id(announcement_id)
    result = announcements_collection.update_one(
        {"_id": object_id},
        {"$set": {
            "message": announcement.message,
            "start_date": announcement.start_date.isoformat() if announcement.start_date else None,
            "expiration_date": announcement.expiration_date.isoformat()
        }}
    )

    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found")

    today = date.today().isoformat()
    doc = announcements_collection.find_one({"_id": object_id})
    return _serialize(doc, today)


@router.delete("/{announcement_id}")
def delete_announcement(
    announcement_id: str,
    teacher: Dict[str, Any] = Depends(get_current_teacher)
) -> Dict[str, str]:
    """Delete an announcement - requires teacher authentication"""
    result = announcements_collection.delete_one({"_id": _parse_id(announcement_id)})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found")

    return {"message": "Announcement deleted"}
