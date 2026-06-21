from decimal import Decimal
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from app.core.database import get_db
from app.models.models import PurchaseOrder, PurchaseItem, PurchaseItemHistory, Supplier, Product
from app.schemas.schemas import PurchaseOrderOut, PurchaseOrderCreate, PurchaseOrderUpdate, PurchaseItemHistoryOut
from app.routers.auth import get_current_user

router = APIRouter()

def _add_history(db, item, change_type, before_qty, after_qty, remark=None):
    history = PurchaseItemHistory(
        item_id=item.id,
        change_type=change_type,
        before_quantity=before_qty,
        after_quantity=after_qty,
        remark=remark
    )
    db.add(history)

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
        pi = PurchaseItem(
            product_id=item.product_id,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            original_quantity=item.quantity
        )
        items.append(pi)
    order = PurchaseOrder(
        supplier_id=data.supplier_id,
        total_amount=total,
        remark=data.remark,
        status='pending',
        items=items
    )
    db.add(order)
    db.flush()
    for item in order.items:
        _add_history(db, item, 'create', 0, item.quantity, '创建采购单')
    db.commit()
    db.refresh(order)
    return order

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
        old_items_by_id = {item.id: item for item in order.items}
        old_items_by_pid = {item.product_id: item for item in order.items}
        new_item_dicts = {}
        total = Decimal("0")

        for item_data in data.items:
            p = db.query(Product).filter(Product.id == item_data.product_id).first()
            if not p: raise HTTPException(status_code=404, detail=f"商品 {item_data.product_id} 不存在")
            if item_data.quantity <= 0:
                raise HTTPException(status_code=400, detail=f"商品 {p.name} 数量必须大于0")
            total += Decimal(str(item_data.unit_cost)) * item_data.quantity

            if item_data.product_id in old_items_by_pid:
                old_item = old_items_by_pid[item_data.product_id]
                old_qty = old_item.quantity
                new_qty = item_data.quantity

                if order.status == 'received' and old_qty != new_qty:
                    diff = new_qty - old_qty
                    if diff < 0 and old_item.product and old_item.product.stock + diff < 0:
                        raise HTTPException(status_code=400, detail=f"商品 {p.name} 库存不足，无法减少采购数量")
                    old_item.product.stock += diff
                    _add_history(db, old_item, 'adjust', old_qty, new_qty, '修改采购数量')

                old_item.quantity = new_qty
                old_item.unit_cost = item_data.unit_cost
                new_item_dicts[old_item.id] = old_item
                del old_items_by_id[old_item.id]
                del old_items_by_pid[item_data.product_id]
            else:
                new_item = PurchaseItem(
                    order_id=order.id,
                    product_id=item_data.product_id,
                    quantity=item_data.quantity,
                    unit_cost=item_data.unit_cost,
                    original_quantity=item_data.quantity
                )
                db.add(new_item)
                db.flush()
                if order.status == 'received':
                    p.stock += item_data.quantity
                _add_history(db, new_item, 'add', 0, item_data.quantity, '新增采购商品')
                new_item_dicts[new_item.id] = new_item

        for old_item in old_items_by_id.values():
            if order.status == 'received':
                if old_item.product:
                    if old_item.product.stock - old_item.quantity < 0:
                        raise HTTPException(status_code=400, detail=f"商品 {old_item.product.name} 库存不足，无法移除该采购项")
                    old_item.product.stock -= old_item.quantity
            _add_history(db, old_item, 'remove', old_item.quantity, 0, '移除采购商品')
            db.delete(old_item)

        order.total_amount = total

    db.commit()
    db.refresh(order)
    return order

@router.put("/{oid}/receive")
def receive_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status != 'pending':
        raise HTTPException(status_code=400, detail="只有待收货的采购单可以确认收货")
    for item in order.items:
        if item.product:
            item.product.stock += item.quantity
        _add_history(db, item, 'receive', item.quantity, item.quantity, '确认收货入库')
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
            _add_history(db, item, 'cancel_rollback', item.quantity, 0, '取消采购单，库存回滚')
    else:
        for item in order.items:
            _add_history(db, item, 'cancel', item.quantity, 0, '取消采购单')
    order.status = 'cancelled'
    db.commit()
    return {"message": "采购单已取消，库存已回滚"}

@router.get("/{oid}/history", response_model=List[PurchaseItemHistoryOut])
def get_order_history(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    all_history = []
    for item in order.items:
        all_history.extend(item.history)
    all_history.sort(key=lambda h: h.created_at, reverse=True)
    return all_history

@router.delete("/{oid}")
def delete_order(oid: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    order = db.query(PurchaseOrder).filter(PurchaseOrder.id == oid).first()
    if not order: raise HTTPException(status_code=404, detail="采购单不存在")
    if order.status == 'received':
        raise HTTPException(status_code=400, detail="已收货的采购单不能删除，请先取消")
    db.delete(order); db.commit()
    return {"message": "采购单已删除"}
