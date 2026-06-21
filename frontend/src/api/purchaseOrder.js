import request from './request.js'

export function listPurchaseOrders(params) {
  return request.get('/purchase-orders', { params })
}

export function getPurchaseOrder(id) {
  return request.get(`/purchase-orders/${id}`)
}

export function getPurchaseOrderHistory(id) {
  return request.get(`/purchase-orders/${id}/history`)
}

export function createPurchaseOrder(data) {
  return request.post('/purchase-orders', data)
}

export function updatePurchaseOrder(id, data) {
  return request.put(`/purchase-orders/${id}`, data)
}

export function receivePurchaseOrder(id) {
  return request.put(`/purchase-orders/${id}/receive`)
}

export function cancelPurchaseOrder(id) {
  return request.put(`/purchase-orders/${id}/cancel`)
}

export function deletePurchaseOrder(id) {
  return request.delete(`/purchase-orders/${id}`)
}
