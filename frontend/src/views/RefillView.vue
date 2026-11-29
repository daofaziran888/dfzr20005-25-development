<template>
  <section class="page refill-page" data-testid="refill-page">
    <header class="page-head">
      <div>
        <h2>余料改灌</h2>
        <p class="page-desc">
          按可用混配余料核对每班实际可加工的净重，选定待排瓶型组合后可直接带到灌装产线排活。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-remainder-create" type="button" @click="openCreate">
          登记混配余料
        </button>
        <button class="btn" data-testid="refill-refresh" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in board.summary" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <div class="refill-layout">
      <aside class="refill-side">
        <h3 class="section-title">混配余料罐</h3>
        <button
          v-for="item in board.remainders"
          :key="item.id"
          class="remainder-card"
          type="button"
          :class="{ active: item.id === selectedId }"
          :data-testid="`remainder-${item.id}`"
          :data-status="item.status"
          @click="selectRemainder(item.id)"
        >
          <span class="remainder-head">
            <strong>{{ item.罐体编号 }}</strong>
            <span class="pill" :class="`pill-${item.status}`">{{ item.status }}</span>
          </span>
          <span class="remainder-meta">
            调配批次 {{ item.关联调配批次 }} · 罐内确认 {{ item.确认可用克数 }} 克
          </span>
          <span class="remainder-meta">
            可再安排 <b>{{ item.可再安排克数 }}</b> 克
            <template v-if="item.交回状态 === '待验收'">
              · 交回 {{ item.交回凭据克数 }} 克待验收
            </template>
          </span>
        </button>
        <p v-if="!board.remainders.length" class="empty-state">暂无混配余料，可先登记换线剩料</p>
      </aside>

      <div class="refill-main">
        <template v-if="selected">
          <section class="panel" data-testid="remainder-detail">
            <div class="panel-head">
              <h3>{{ selected.罐体编号 }} 余料明细</h3>
              <span class="pill" :class="`pill-${selected.status}`">{{ selected.status }}</span>
            </div>
            <dl class="metric-grid">
              <div>
                <dt>剩余毛重</dt>
                <dd>{{ selected.剩余毛重克数 }} 克</dd>
              </div>
              <div>
                <dt>换桶损耗</dt>
                <dd>{{ selected.换桶损耗克数 }} 克</dd>
              </div>
              <div>
                <dt>确认可用</dt>
                <dd data-testid="confirmed-grams">{{ selected.确认可用克数 }} 克</dd>
              </div>
              <div>
                <dt>工单占用</dt>
                <dd>{{ selected.已占用克数 }} 克</dd>
              </div>
              <div>
                <dt>方案预留</dt>
                <dd>{{ selected.已预留克数 }} 克</dd>
              </div>
              <div>
                <dt>可再安排</dt>
                <dd><b>{{ selected.可再安排克数 }}</b> 克</dd>
              </div>
              <div>
                <dt>罐内余料</dt>
                <dd>{{ selected.余料验收状态 }}</dd>
              </div>
              <div>
                <dt>交回凭据</dt>
                <dd>
                  {{ selected.交回凭据克数 }} 克 · {{ selected.交回状态 }}
                  <template v-if="selected.交回产线">（{{ selected.交回产线 }}）</template>
                </dd>
              </div>
            </dl>
            <div class="panel-actions">
              <button
                v-if="selected.余料验收状态 !== '已验收'"
                class="btn"
                data-testid="accept-remainder"
                type="button"
                @click="runRemainderAction('验收余料')"
              >
                验收罐内余料
              </button>
              <button
                v-if="selected.交回状态 === '待验收'"
                class="btn"
                data-testid="accept-return"
                type="button"
                @click="runRemainderAction('验收交回')"
              >
                验收交回凭据
              </button>
              <button
                class="btn ghost"
                data-testid="withdraw-remainder"
                type="button"
                @click="runRemainderAction('撤回记录')"
              >
                撤回余料
              </button>
            </div>
            <p v-if="selected.status === '待核'" class="hint-text" data-testid="pending-hint">
              停工余料尚未验收，保持待核；验收前不会生成待排瓶型组合。
            </p>
          </section>

          <section class="panel" data-testid="plan-panel">
            <div class="panel-head">
              <h3>待排瓶型组合</h3>
              <span class="hint-text">按确认可用克数测算，含换桶损耗</span>
            </div>
            <table class="data-table">
              <thead>
                <tr>
                  <th>瓶型</th>
                  <th>适用产线</th>
                  <th>方案可做瓶数</th>
                  <th>方案净重</th>
                  <th>每班净重</th>
                  <th>每班瓶数</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="plan in selected.全部方案"
                  :key="plan.id"
                  :data-testid="`plan-${plan.id}`"
                  :data-status="plan.status"
                >
                  <td>{{ plan.瓶型规格 }}</td>
                  <td>{{ plan.适用产线 }}</td>
                  <td>{{ plan.计划瓶数 }}</td>
                  <td>{{ plan.计划克数 }} 克</td>
                  <td>{{ plan.每班净重克数 }} 克</td>
                  <td>{{ plan.每班瓶数 }}</td>
                  <td>{{ plan.status }}</td>
                  <td class="row-actions">
                    <template v-if="plan.status === '待排'">
                      <input
                        v-model="bottleDraft[plan.id]"
                        class="bottle-input"
                        type="number"
                        min="1"
                        :max="Number(plan.每班瓶数)"
                        :data-testid="`bottles-${plan.id}`"
                        aria-label="计划瓶数"
                      />
                      <button
                        class="link"
                        :data-testid="`accept-plan-${plan.id}`"
                        type="button"
                        @click="acceptPlan(plan)"
                      >
                        接受方案
                      </button>
                    </template>
                    <template v-else-if="plan.status === '已接受'">
                      <button
                        class="link"
                        :data-testid="`schedule-plan-${plan.id}`"
                        type="button"
                        @click="schedulePlan(plan)"
                      >
                        带去灌装排活
                      </button>
                      <button
                        class="link"
                        :data-testid="`withdraw-plan-${plan.id}`"
                        type="button"
                        @click="withdrawPlan(plan)"
                      >
                        撤回方案
                      </button>
                    </template>
                    <template v-else-if="plan.status === '已排产'">
                      <span class="hint-text">已排上机第 {{ plan.上机次序 || '—' }} 序</span>
                    </template>
                    <span v-else class="hint-text">—</span>
                  </td>
                </tr>
                <tr v-if="!selected.全部方案.length">
                  <td colspan="8" class="empty-state">
                    {{ selected.status === '待核' ? '余料待核，验收后再生成待排瓶型组合' : '暂无可排瓶型组合' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </section>

          <section class="panel" data-testid="work-order-panel">
            <div class="panel-head">
              <h3>灌装工单</h3>
              <span class="hint-text">已开工保留原领料量；关闭待开工单可释放重量</span>
            </div>
            <table class="data-table">
              <thead>
                <tr>
                  <th>工单</th>
                  <th>瓶型</th>
                  <th>产线</th>
                  <th>上机次序</th>
                  <th>领料净重</th>
                  <th>完工瓶数</th>
                  <th>完工剩余</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="order in selected.灌装工单" :key="order.id" :data-testid="`order-${order.id}`" :data-status="order.status">
                  <td>{{ order.工单编号 || order.id }}</td>
                  <td>{{ order.瓶型规格 }}</td>
                  <td>{{ order.适用产线 }}</td>
                  <td>{{ order.上机次序 || '—' }}</td>
                  <td>{{ order.领料净重克数 }} 克</td>
                  <td>{{ order.完工瓶数 ?? '—' }}</td>
                  <td>{{ order.完工剩余克数 ?? '—' }} 克</td>
                  <td>{{ order.status }}</td>
                  <td class="row-actions">
                    <button
                      v-if="order.status === '待开工'"
                      class="link"
                      :data-testid="`start-order-${order.id}`"
                      type="button"
                      @click="runOrderAction(order, '开工灌装')"
                    >
                      开工灌装
                    </button>
                    <button
                      v-if="order.status === '待开工'"
                      class="link"
                      :data-testid="`close-order-${order.id}`"
                      type="button"
                      @click="runOrderAction(order, '关闭工单')"
                    >
                      关闭工单
                    </button>
                    <button
                      v-if="order.status === '已开工'"
                      class="link"
                      :data-testid="`complete-order-${order.id}`"
                      type="button"
                      @click="openComplete(order)"
                    >
                      确认完工
                    </button>
                    <span v-if="order.status === '已完工' || order.status === '已关闭'" class="hint-text">—</span>
                  </td>
                </tr>
                <tr v-if="!selected.灌装工单.length">
                  <td colspan="9" class="empty-state">暂无改灌工单，先从待排组合接受方案再排活</td>
                </tr>
              </tbody>
            </table>
          </section>

          <section class="panel" data-testid="summary-panel">
            <div class="panel-head">
              <h3>实际排成与余料小结</h3>
              <button class="btn ghost" data-testid="load-summary" type="button" @click="loadSummary">刷新小结</button>
            </div>
            <p v-if="summary" class="summary-line">
              确认可用 <b>{{ summary.确认可用克数 }}</b> 克 ·
              实际排成 <b>{{ summary.实际排成瓶数 }}</b> 瓶 ·
              剩余可安排 <b>{{ summary.可再安排克数 }}</b> 克
            </p>
            <p v-else class="hint-text">点击刷新小结查看实际排成瓶数和剩余余料。</p>
          </section>
        </template>

        <p v-else class="empty-state panel">左侧选择一个混配余料罐查看待排瓶型组合。</p>
      </div>
    </div>

    <p class="message-text" :class="{ 'error-text': errorMessage }" data-testid="refill-message">
      {{ errorMessage || message }}
    </p>

    <div v-if="showCreate" class="modal-backdrop" data-testid="remainder-create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记混配余料</h3>
        <label v-for="field in createFields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`remainder-create-${field}`" :required="requiredFields.includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-remainder-create" type="submit" :disabled="busy">
            {{ busy ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="completeTarget" class="modal-backdrop" data-testid="complete-modal">
      <form class="modal" @submit.prevent="submitComplete">
        <h3>确认完工 · {{ completeTarget.工单编号 }}</h3>
        <label class="create-field">
          <span>完工瓶数</span>
          <input v-model="completeValues.bottles" data-testid="complete-bottles" type="number" min="0" required />
        </label>
        <label class="create-field">
          <span>完工剩余克数</span>
          <input v-model="completeValues.remaining" data-testid="complete-remaining" type="number" min="0" required />
        </label>
        <p class="hint-text">原领料量 {{ completeTarget.领料净重克数 }} 克，单瓶净重 {{ completeTarget.单瓶净重克数 }} 克。</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="completeTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-complete" type="submit" :disabled="busy">确认完工</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'

import {
  createRemainder,
  loadRefillBoard,
  loadRefillSummary,
  planAction,
  remainderAction,
  scheduleFromPlan,
  workOrderAction,
} from '@/api/refill-service'
import type {
  RefillBoard,
  RefillPlan,
  RefillSummary,
  Remainder,
  WorkOrder,
} from '@/api/refill-service'

const board = ref<RefillBoard>({ summary: [], remainders: [], plans: [], workOrders: [], lines: [] })
const selectedId = ref<number | null>(null)
const summary = ref<RefillSummary | null>(null)
const message = ref('')
const errorMessage = ref('')
const busy = ref(false)
const showCreate = ref(false)
const createValues = ref<Record<string, string>>({})
const bottleDraft = reactive<Record<number, number | string>>({})
const completeTarget = ref<WorkOrder | null>(null)
const completeValues = reactive({ bottles: '', remaining: '0' })

const createFields = [
  '罐体编号',
  '关联调配批次',
  '剩余毛重克数',
  '换桶损耗克数',
  '交回凭据克数',
  '交回产线',
  '备注说明',
]
const requiredFields = ['罐体编号', '关联调配批次', '剩余毛重克数']

const selected = computed<Remainder | null>(() => {
  if (selectedId.value === null) return null
  return board.value.remainders.find((item) => item.id === selectedId.value) ?? null
})

watch(
  () => selected.value?.全部方案,
  (plans) => {
    plans?.forEach((plan) => {
      if (plan.status === '待排' && bottleDraft[plan.id] === undefined) {
        bottleDraft[plan.id] = Number(plan.计划瓶数)
      }
    })
  },
  { immediate: true },
)

function setMessage(text: string, isError = false) {
  message.value = isError ? '' : text
  errorMessage.value = isError ? text : ''
}

async function reload() {
  try {
    const payload = await loadRefillBoard()
    board.value = payload
    if (selectedId.value === null && payload.remainders.length) {
      selectedId.value = payload.remainders[0].id
    }
    if (selectedId.value !== null) {
      await refreshSelection()
    }
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '余料改灌看板读取失败', true)
  }
}

async function refreshSelection() {
  // 看板已经带明细，选中项直接从最新看板里取，避免额外请求。
  summary.value = null
}

function selectRemainder(id: number) {
  selectedId.value = id
  summary.value = null
}

function openCreate() {
  createValues.value = Object.fromEntries(createFields.map((field) => [field, '']))
  showCreate.value = true
}

async function submitCreate() {
  busy.value = true
  try {
    const result = await createRemainder(createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    setMessage(result.message)
    await reload()
    if (result.entry) selectedId.value = result.entry.id
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '登记失败', true)
  } finally {
    busy.value = false
  }
}

async function runRemainderAction(action: string) {
  if (!selected.value) return
  busy.value = true
  try {
    const result = await remainderAction(selected.value.id, action)
    if (!result.ok) throw new Error(result.message)
    setMessage(result.message)
    await reload()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '操作失败', true)
  } finally {
    busy.value = false
  }
}

async function acceptPlan(plan: RefillPlan) {
  busy.value = true
  try {
    const bottles = bottleDraft[plan.id] ?? plan.计划瓶数
    const result = await planAction(plan.id, '接受方案', { 计划瓶数: bottles })
    if (!result.ok) throw new Error(result.message)
    setMessage(result.message)
    await reload()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '接受方案失败', true)
  } finally {
    busy.value = false
  }
}

async function withdrawPlan(plan: RefillPlan) {
  busy.value = true
  try {
    const result = await planAction(plan.id, '撤回方案')
    if (!result.ok) throw new Error(result.message)
    setMessage(result.message)
    await reload()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '撤回方案失败', true)
  } finally {
    busy.value = false
  }
}

async function schedulePlan(plan: RefillPlan) {
  busy.value = true
  try {
    const result = await scheduleFromPlan(plan.id)
    if (!result.ok) throw new Error(result.message)
    setMessage(result.message)
    await reload()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '排活失败', true)
  } finally {
    busy.value = false
  }
}

async function runOrderAction(order: WorkOrder, action: string) {
  busy.value = true
  try {
    const result = await workOrderAction(order.id, action)
    if (!result.ok) throw new Error(result.message)
    setMessage(result.message)
    await reload()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '工单操作失败', true)
  } finally {
    busy.value = false
  }
}

function openComplete(order: WorkOrder) {
  completeTarget.value = order
  completeValues.bottles = String(order.计划瓶数 ?? '')
  completeValues.remaining = '0'
}

async function submitComplete() {
  if (!completeTarget.value) return
  busy.value = true
  try {
    const result = await workOrderAction(completeTarget.value.id, '确认完工', {
      完工瓶数: completeValues.bottles,
      完工剩余克数: completeValues.remaining,
    })
    if (!result.ok) throw new Error(result.message)
    completeTarget.value = null
    setMessage(result.message)
    await reload()
    if (selectedId.value !== null) await loadSummary()
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '完工登记失败', true)
  } finally {
    busy.value = false
  }
}

async function loadSummary() {
  if (selectedId.value === null) return
  try {
    summary.value = await loadRefillSummary(selectedId.value)
  } catch (error) {
    setMessage(error instanceof Error ? error.message : '小结读取失败', true)
  }
}

onMounted(reload)
</script>

<style scoped>
.refill-layout {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: 14px;
  align-items: start;
}
.refill-side {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.section-title {
  font-size: 14px;
  margin: 4px 0;
}
.remainder-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: left;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  cursor: pointer;
}
.remainder-card.active {
  border-color: var(--brand);
  box-shadow: 0 0 0 1px var(--brand);
}
.remainder-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.remainder-meta {
  font-size: 12px;
  color: var(--muted);
}
.refill-main {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.panel {
  background: #fafbfc;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.panel-head h3 {
  margin: 0;
  font-size: 14px;
}
.panel-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
}
.metric-grid dt {
  font-size: 12px;
  color: var(--muted);
}
.metric-grid dd {
  margin: 2px 0 0;
  font-size: 14px;
}
.bottle-input {
  width: 64px;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 2px 6px;
}
.pill {
  display: inline-block;
  border-radius: 999px;
  padding: 1px 8px;
  font-size: 12px;
  background: #e2e8f0;
}
.pill-可用 {
  background: #dcfce7;
  color: #166534;
}
.pill-待核 {
  background: #fef3c7;
  color: #92400e;
}
.hint-text {
  color: var(--muted);
  font-size: 12px;
}
.summary-line {
  margin: 0;
  font-size: 13px;
}
.message-text {
  margin-top: 10px;
  font-size: 13px;
  color: #166534;
}
@media (max-width: 960px) {
  .refill-layout {
    grid-template-columns: 1fr;
  }
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
