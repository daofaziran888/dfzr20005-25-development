/** 余料改灌接口：余料、待排组合、方案和灌装工单统一走 /api/refill。 */
import { request } from './client'
import type { ActionResult } from '@/data/types'

export type Remainder = {
  id: number
  status: string
  pending: boolean
  罐体编号: string
  关联调配批次: number | string
  剩余毛重克数: number | string
  换桶损耗克数: number | string
  余料验收状态: string
  交回凭据克数: number | string
  交回产线?: string
  交回状态: string
  备注说明?: string
  确认可用克数: number
  已占用克数: number
  已预留克数: number
  可再安排克数: number
  待排组合: RefillPlan[]
  全部方案: RefillPlan[]
  灌装工单: WorkOrder[]
  [field: string]: unknown
}

export type RefillPlan = {
  id: number
  status: string
  关联混配余料: number | string
  关联调配批次: number | string
  瓶型规格: string
  单瓶净重克数: number | string
  计划瓶数: number | string
  计划克数: number | string
  每班净重克数: number | string
  每班瓶数: number | string
  适用产线: string
  上机次序?: number | string
  方案编号?: string
  [field: string]: unknown
}

export type WorkOrder = {
  id: number
  status: string
  工单编号?: string
  瓶型规格?: string
  计划瓶数?: number | string
  领料净重克数?: number | string
  适用产线?: string
  上机次序?: number | string
  完工瓶数?: number | string
  完工剩余克数?: number | string
  [field: string]: unknown
}

export type ProductionLine = {
  id: number
  status: string
  产线名称: string
  当前瓶型: string
  线体状态: string
  适用瓶型: string
  单瓶净重克数: number | string
  单班瓶数: number | string
  [field: string]: unknown
}

export type RefillBoard = {
  summary: { label: string; value: number }[]
  remainders: Remainder[]
  plans: RefillPlan[]
  workOrders: WorkOrder[]
  lines: ProductionLine[]
}

export type RefillSummary = {
  确认可用克数: number
  可再安排克数: number
  实际排成瓶数: number
  工单: WorkOrder[]
}

async function readJson<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) throw new Error(fallback)
  return (await response.json()) as T
}

export async function loadRefillBoard(): Promise<RefillBoard> {
  return readJson(await request('/api/refill/board'), '余料改灌看板读取失败')
}

export async function loadRemainder(id: number): Promise<Remainder> {
  return readJson(await request(`/api/refill/remainders/${id}`), '余料明细读取失败')
}

export async function createRemainder(
  values: Record<string, string>,
): Promise<ActionResult & { entry?: Remainder }> {
  const response = await request('/api/refill/remainders', {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function remainderAction(
  id: number,
  action: string,
): Promise<ActionResult & { entry?: Remainder }> {
  const response = await request(`/api/refill/remainders/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function planAction(
  id: number,
  action: string,
  values: Record<string, string | number> = {},
): Promise<ActionResult & { entry?: RefillPlan }> {
  const response = await request(`/api/refill/plans/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

export async function scheduleFromPlan(
  planId: number,
): Promise<ActionResult & { entry?: WorkOrder }> {
  const response = await request('/api/refill/work-orders', {
    method: 'POST',
    body: JSON.stringify({ values: { 关联改灌方案: planId } }),
  })
  return await response.json()
}

export async function workOrderAction(
  id: number,
  action: string,
  values: Record<string, string | number> = {},
): Promise<ActionResult & { entry?: WorkOrder }> {
  const response = await request(`/api/refill/work-orders/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, values }),
  })
  return await response.json()
}

export async function loadRefillSummary(id: number): Promise<RefillSummary> {
  return readJson(await request(`/api/refill/summary/${id}`), '余料小结读取失败')
}
