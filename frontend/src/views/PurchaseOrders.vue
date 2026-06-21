<template>
  <div>
    <div class="toolbar">
      <el-button type="primary" @click="openDialog()">新建采购单</el-button>
      <el-button @click="openSupplierDialog()">供应商管理</el-button>
      <el-select v-model="filterStatus" placeholder="状态" clearable style="width: 120px; margin-left: 12px;">
        <el-option label="待收货" value="pending" />
        <el-option label="已收货" value="received" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
    </div>

    <el-table :data="filteredList" size="small" border>
      <el-table-column prop="id" label="单号" width="80" />
      <el-table-column prop="supplier.name" label="供应商" width="140" />
      <el-table-column prop="total_amount" label="总金额" width="100" />
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)" size="small">{{ statusText(row.status) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="160">
        <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column prop="received_at" label="收货时间" width="160">
        <template #default="{ row }">{{ row.received_at ? fmtDate(row.received_at) : '-' }}</template>
      </el-table-column>
      <el-table-column prop="remark" label="备注" show-overflow-tooltip />
      <el-table-column label="操作" width="340">
        <template #default="{ row }">
          <el-button size="small" text type="primary" v-if="row.status === 'pending'" @click="receive(row.id)">确认收货</el-button>
          <el-button size="small" text type="warning" v-if="row.status !== 'cancelled'" @click="cancel(row.id)">取消</el-button>
          <el-button size="small" text v-if="row.status !== 'cancelled'" @click="openDialog(row)">编辑</el-button>
          <el-button size="small" text @click="viewItems(row)">明细</el-button>
          <el-button size="small" text type="info" @click="viewHistory(row)">变更历史</el-button>
          <el-button size="small" text type="danger" v-if="row.status !== 'received'" @click="remove(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingOrder ? '编辑采购单' : '新建采购单'" width="680px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="供应商">
          <el-select v-model="form.supplier_id" filterable style="width: 100%">
            <el-option v-for="s in suppliers" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="采购商品">
          <div v-for="(item, idx) in form.items" :key="idx" class="item-row">
            <el-select v-model="item.product_id" filterable placeholder="选择商品" style="width: 200px;">
              <el-option v-for="p in products" :key="p.id" :label="p.name" :value="p.id" />
            </el-select>
            <el-input-number v-model="item.quantity" :min="1" style="width: 90px; margin-left: 8px;" />
            <el-input-number v-model="item.unit_cost" :min="0" :precision="2" style="width: 110px; margin-left: 8px;" />
            <el-button type="danger" text style="margin-left: 8px;" @click="removeItem(idx)">删除</el-button>
          </div>
          <el-button type="primary" text @click="addItem">+ 添加商品</el-button>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="itemsVisible" title="采购明细" width="560px">
      <el-table :data="selectedItems" size="small" border>
        <el-table-column prop="product.name" label="商品" />
        <el-table-column prop="original_quantity" label="原始数量" width="90">
          <template #default="{ row }">
            <el-tag size="small" type="info" effect="plain">{{ row.original_quantity }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="quantity" label="当前数量" width="90" />
        <el-table-column prop="unit_cost" label="进价" width="100" />
        <el-table-column label="变更次数" width="90">
          <template #default="{ row }">
            <el-tag size="small" type="warning" v-if="row.history && row.history.length > 1">{{ row.history.length }}</el-tag>
            <span v-else>-</span>
          </template>
        </el-table-column>
      </el-table>
      <div style="margin-top: 10px; font-size: 12px; color: #909399;">
        * 原始数量为采购单创建时的初始进货数量，修改不会影响此值
      </div>
    </el-dialog>

    <el-dialog v-model="historyVisible" title="采购单变更历史" width="600px">
      <el-table :data="historyList" size="small" border>
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="变更类型" width="100">
          <template #default="{ row }">
            <el-tag :type="changeTypeColor(row.change_type)" size="small">{{ changeTypeText(row.change_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="item_id" label="明细ID" width="80" />
        <el-table-column prop="before_quantity" label="变更前" width="80" />
        <el-table-column prop="after_quantity" label="变更后" width="80" />
        <el-table-column label="数量变化" width="80">
          <template #default="{ row }">
            <span :style="{ color: row.after_quantity - row.before_quantity >= 0 ? '#67c23a' : '#f56c6c' }">
              {{ row.after_quantity - row.before_quantity >= 0 ? '+' : '' }}{{ row.after_quantity - row.before_quantity }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="说明" show-overflow-tooltip />
      </el-table>
    </el-dialog>

    <el-dialog v-model="supplierDialogVisible" title="供应商管理" width="560px">
      <div class="supplier-toolbar">
        <el-button type="primary" size="small" @click="openSupplierForm()">新增供应商</el-button>
      </div>
      <el-table :data="suppliers" size="small" border>
        <el-table-column prop="name" label="名称" />
        <el-table-column prop="contact_person" label="联系人" width="100" />
        <el-table-column prop="phone" label="电话" width="130" />
        <el-table-column prop="address" label="地址" show-overflow-tooltip />
        <el-table-column label="操作" width="140">
          <template #default="{ row }">
            <el-button size="small" text @click="openSupplierForm(row)">编辑</el-button>
            <el-button size="small" text type="danger" @click="removeSupplier(row.id)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-dialog v-model="supplierFormVisible" :title="editingSupplier ? '编辑供应商' : '新增供应商'" width="480px" append-to-body>
        <el-form :model="supplierForm" label-width="80px">
          <el-form-item label="名称"><el-input v-model="supplierForm.name" /></el-form-item>
          <el-form-item label="联系人"><el-input v-model="supplierForm.contact_person" /></el-form-item>
          <el-form-item label="电话"><el-input v-model="supplierForm.phone" /></el-form-item>
          <el-form-item label="地址"><el-input v-model="supplierForm.address" /></el-form-item>
          <el-form-item label="备注"><el-input v-model="supplierForm.remark" type="textarea" :rows="2" /></el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="supplierFormVisible = false">取消</el-button>
          <el-button type="primary" @click="submitSupplier">保存</el-button>
        </template>
      </el-dialog>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listPurchaseOrders, createPurchaseOrder, updatePurchaseOrder,
  receivePurchaseOrder, cancelPurchaseOrder, deletePurchaseOrder,
  getPurchaseOrderHistory
} from '../api/purchaseOrder.js'
import { listSuppliers, createSupplier, updateSupplier, deleteSupplier } from '../api/supplier.js'
import { listProducts } from '../api/product.js'

const list = ref([])
const suppliers = ref([])
const products = ref([])
const filterStatus = ref('')
const dialogVisible = ref(false)
const itemsVisible = ref(false)
const selectedItems = ref([])
const historyVisible = ref(false)
const historyList = ref([])
const editingOrder = ref(null)
const form = ref({ items: [] })

const supplierDialogVisible = ref(false)
const supplierFormVisible = ref(false)
const editingSupplier = ref(null)
const supplierForm = ref({})

const filteredList = computed(() => {
  if (!filterStatus.value) return list.value
  return list.value.filter(o => o.status === filterStatus.value)
})

function statusText(s) {
  const map = { pending: '待收货', received: '已收货', cancelled: '已取消' }
  return map[s] || s
}

function statusType(s) {
  const map = { pending: 'warning', received: 'success', cancelled: 'info' }
  return map[s] || ''
}

function changeTypeText(t) {
  const map = {
    create: '创建',
    receive: '收货入库',
    adjust: '数量调整',
    add: '新增商品',
    remove: '移除商品',
    cancel: '取消',
    cancel_rollback: '取消回滚'
  }
  return map[t] || t
}

function changeTypeColor(t) {
  const map = {
    create: 'primary',
    receive: 'success',
    adjust: 'warning',
    add: 'success',
    remove: 'danger',
    cancel: 'info',
    cancel_rollback: 'danger'
  }
  return map[t] || ''
}

function fmtDate(d) {
  if (!d) return '-'
  return d.split('T').join(' ')
}

async function load() {
  list.value = await listPurchaseOrders()
  suppliers.value = await listSuppliers()
  products.value = await listProducts()
}

function openDialog(row) {
  if (row) {
    editingOrder.value = row
    form.value = {
      supplier_id: row.supplier_id,
      remark: row.remark,
      items: row.items.map(i => ({ product_id: i.product_id, quantity: i.quantity, unit_cost: i.unit_cost }))
    }
  } else {
    editingOrder.value = null
    form.value = { items: [], remark: '' }
  }
  dialogVisible.value = true
}

function addItem() {
  form.value.items.push({ product_id: '', quantity: 1, unit_cost: 0 })
}

function removeItem(idx) {
  form.value.items.splice(idx, 1)
}

async function submit() {
  if (!form.value.supplier_id) {
    ElMessage.warning('请选择供应商')
    return
  }
  if (!form.value.items.length) {
    ElMessage.warning('请添加采购商品')
    return
  }
  for (const it of form.value.items) {
    if (!it.product_id) {
      ElMessage.warning('请选择商品')
      return
    }
  }
  if (editingOrder.value) {
    await updatePurchaseOrder(editingOrder.value.id, form.value)
  } else {
    await createPurchaseOrder(form.value)
  }
  dialogVisible.value = false
  await load()
  ElMessage.success('保存成功')
}

async function receive(id) {
  await ElMessageBox.confirm('确认收货？确认后商品库存将自动增加。', '提示', { type: 'warning' })
  await receivePurchaseOrder(id)
  await load()
  ElMessage.success('已确认收货，库存已更新')
}

async function cancel(id) {
  await ElMessageBox.confirm('确认取消该采购单？如已收货，库存将同步回滚。', '提示', { type: 'warning' })
  await cancelPurchaseOrder(id)
  await load()
  ElMessage.success('采购单已取消')
}

function viewItems(row) {
  selectedItems.value = row.items || []
  itemsVisible.value = true
}

async function viewHistory(row) {
  historyList.value = await getPurchaseOrderHistory(row.id)
  historyVisible.value = true
}

async function remove(id) {
  await ElMessageBox.confirm('确认删除该采购单？', '提示', { type: 'warning' })
  await deletePurchaseOrder(id)
  await load()
}

function openSupplierDialog() {
  supplierDialogVisible.value = true
}

function openSupplierForm(row) {
  if (row) {
    editingSupplier.value = row
    supplierForm.value = { ...row }
  } else {
    editingSupplier.value = null
    supplierForm.value = {}
  }
  supplierFormVisible.value = true
}

async function submitSupplier() {
  if (!supplierForm.value.name) {
    ElMessage.warning('请填写供应商名称')
    return
  }
  if (editingSupplier.value) {
    await updateSupplier(editingSupplier.value.id, supplierForm.value)
  } else {
    await createSupplier(supplierForm.value)
  }
  supplierFormVisible.value = false
  await load()
  ElMessage.success('保存成功')
}

async function removeSupplier(id) {
  await ElMessageBox.confirm('确认删除该供应商？', '提示', { type: 'warning' })
  try {
    await deleteSupplier(id)
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '删除失败')
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar { margin-bottom: 12px; }
.item-row { display: flex; align-items: center; margin-bottom: 8px; }
.supplier-toolbar { margin-bottom: 10px; }
</style>
