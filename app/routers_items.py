"""Review actions on extracted items: approve, reject, reset, or edit the wording."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ExtractedItem
from app.routers_extraction import item_out
from app.schemas import ItemOut, ItemUpdate

router = APIRouter(prefix="/api/items", tags=["review"])


@router.patch("/{item_id}", response_model=ItemOut)
def update_item(item_id: int, body: ItemUpdate, db: Session = Depends(get_db)) -> ItemOut:
    item = db.get(ExtractedItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")

    if body.review_status is not None:
        item.review_status = body.review_status

    if body.text is not None:
        content = dict(item.content)  # a new dict, so SQLAlchemy notices the JSON changed
        key = "story" if item.kind == "USER_STORY" else "text"
        content[key] = body.text.strip()
        content["edited"] = True
        item.content = content

    db.commit()
    db.refresh(item)
    return item_out(item)
