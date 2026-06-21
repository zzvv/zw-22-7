from decimal import Decimal
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.models.models import PurchaseOrder, PurchaseItem, Supplier, Product
from app.schemas.schemas import PurchaseOrderOut, PurchaseOrderCreate, PurchaseOrderUpdate
from app.routers.auth import get_current_user

router = APIRouter()

@router.get("", response_model=List[PurchaseOrderOut])
def list_orders(status: Optional[str] = None, supplier_id: Optional[int] = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    q = db.query(PurchaseOrder)
    if status: q = q.filter(PurchaseOrder.status == status)
    if supplier_id: q = q.filter(PurchaseOrder.supplier_id == supplier_id)
    return q.order_by(PurchaseOrder.created_at.desc()).all()

@router.get("/{oid}", response_model=PurchaseOrderOut)
def get_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    return order

@router.post("", response_model=PurchaseOrderOut)
def create_order(data: PurchaseOrderCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    supplier = db.query(Supplier).filter(Supplier.id == data.supplier_id).first()
    if not supplier: raise HTTPException(status_code=404, detail="供应商不存在")
    total = Decimal("0")
    items = []
    for item in data.items:
        p = db.query(Product).filter(Product.id == item.product_id).first()
        if not p: raise HTTPException(status_code=404, detail=f"商品 {item.product_id} 不存在")
        if item.quantity <= 0:
            raise HTTPException(status_code=400, detail=f"商品 {p.name} 数量必须大于0")
        total += Decimal(str(item.unit_cost)) * item.quantity
        items.append(PurchaseItem(
            product_id=item.product_id,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            original_quantity=item.quantity
        ))
    order = PurchaseOrder(
        supplier_id=data.supplier_id,
        total_amount=total,
        remark=data.remark,
        status='pending',
        items=items
    )
    db.add(order); db.commit(); db.refresh(order); return order

@router.put("/{oid}", response_model=PurchaseOrderOut)
def update_order(oid: int, data: PurchaseOrderUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status == 'cancelled':
        raise HTTPException(status_code=400, detail="已取消的采购单不能修改")

    if data.supplier_id is not None:
        supplier = db.query(Supplier).filter(Supplier.id == data.supplier_id).first()
        if not supplier: raise HTTPException(status_code=404, detail="供应商不存在")
        order.supplier_id = data.supplier_id

    if data.remark is not None:
        order.remark = data.remark

    if data.items is not None:
        if order.status == 'received':
            for old_item in order.items:
                if old_item.product:
                    old_item.product.stock -= old_item.quantity

        for old_item in order.items:
            db.delete(old_item)
        db.flush()

        total = Decimal("0")
        new_items = []
        for item in data.items:
            p = db.query(Product).filter(Product.id == item.product_id).first()
            if not p: raise HTTPException(status_code=404, detail=f"商品 {item.product_id} 不存在")
            if item.quantity <= 0:
                raise HTTPException(status_code=400, detail=f"商品 {p.name} 数量必须大于0")
            total += Decimal(str(item.unit_cost)) * item.quantity
            new_item = PurchaseItem(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
                original_quantity=item.quantity
            )
            new_items.append(new_item)
            if order.status == 'received':
                p.stock += item.quantity

        order.items = new_items
        order.total_amount = total

    db.commit(); db.refresh(order); return order

@router.put("/{oid}/receive")
def receive_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status != 'pending':
        raise HTTPException(status_code=400, detail="只有待收货的采购单可以确认收货")
    for item in order.items:
        if item.product:
            item.product.stock += item.quantity
    order.status = 'received'
    order.received_at = datetime.now()
    db.commit()
    return {"message": "采购单已收货，库存已更新"}

@router.put("/{oid}/cancel")
def cancel_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status == 'cancelled':
        raise HTTPException(status_code=400, detail="采购单已取消")
    if order.status == 'received':
        for item in order.items:
            if item.product:
                new_stock = item.product.stock - item.quantity
                if new_stock < 0:
                    raise HTTPException(status_code=400, detail=f"商品 {item.product.name} 库存不足，无法取消（当前库存: {item.product.stock}）")
                item.product.stock = new_stock
    order.status = 'cancelled'
    db.commit()
    return {"message": "采购单已取消，库存已回滚"}

@router.delete("/{oid}")
def delete_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status == 'received':
        raise HTTPException(status_code=400, detail="已收货的采购单不能删除，请先取消")
    db.delete(order); db.commit()
    return {"message": "采购单已删除"}
