from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.models.models import Supplier
from app.schemas.schemas import SupplierOut, SupplierCreate
from app.routers.auth import get_current_user

router = APIRouter()

@router.get("", response_model=List[SupplierOut])
def list_suppliers(keyword: Optional[str] = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    q = db.query(Supplier)
    if keyword:
        q = q.filter(Supplier.name.like(f"%{keyword}%"))
    return q.order_by(Supplier.created_at.desc()).all()

@router.post("", response_model=SupplierOut)
def create_supplier(data: SupplierCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    s = Supplier(**data.dict())
    db.add(s); db.commit(); db.refresh(s); return s

@router.put("/{sid}", response_model=SupplierOut)
def update_supplier(sid: int, data: SupplierCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    s = db.query(Supplier).filter(Supplier.id == sid).first()
    if not s: raise HTTPException(status_code=404, detail="供应商不存在")
    for k, v in data.dict().items(): setattr(s, k, v)
    db.commit(); db.refresh(s); return s

@router.delete("/{sid}")
def delete_supplier(sid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    s = db.query(Supplier).filter(Supplier.id == sid).first()
    if not s: raise HTTPException(status_code=404, detail="供应商不存在")
    if s.purchase_orders:
        raise HTTPException(status_code=400, detail="该供应商存在采购单，无法删除")
    db.delete(s); db.commit()
    return {"message": "供应商已删除"}
