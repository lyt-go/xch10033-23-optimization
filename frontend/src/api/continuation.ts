/** 换井续接联专项接口封装：统一前缀 /api/well-continuation（后端同时挂载下划线与别名前缀）。 */
import { request } from './client'

export type WcSnapshot = Record<string, any>

async function wcCall<T = WcSnapshot>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(`/api/well-continuation${path}`, init)
  const data = (await response.json().catch(() => ({}))) as Record<string, any>
  if (!response.ok || data?.ok === false) {
    const detail = data?.message || `接口返回 ${response.status}，操作未生效`
    const error = new Error(detail) as Error & { code?: string; data?: Record<string, any> }
    error.code = data?.code
    error.data = data
    throw error
  }
  return data as T
}

function post(path: string, body: Record<string, any> = {}) {
  return wcCall(path, { method: 'POST', body: JSON.stringify(body) })
}

export const continuationApi = {
  scenario: () => wcCall<WcSnapshot>('/scenario'),
  reset: () => post('/reset'),
  replay: () => post('/scenario/replay'),
  uploadVoucher: (payload: Record<string, any>) => post('/vouchers/upload', payload),
  writeOffLink: (linkNo: string, payload: Record<string, any> = {}) =>
    post(`/links/${encodeURIComponent(linkNo)}/write-off`, payload),
  confirmStop: (noticeNo: string, payload: Record<string, any> = {}) =>
    post(`/stop-notices/${encodeURIComponent(noticeNo)}/confirm`, payload),
  claimAdd: (addNo: string, payload: Record<string, any>) =>
    post(`/add-tests/${encodeURIComponent(addNo)}/claim`, payload),
  eligibility: (addNo: string) => post(`/add-tests/${encodeURIComponent(addNo)}/eligibility`),
  viewEligibility: (addNo: string) =>
    wcCall<WcSnapshot>(`/add-tests/${encodeURIComponent(addNo)}/eligibility`),
  depart: (addNo: string, payload: Record<string, any> = {}) =>
    post(`/add-tests/${encodeURIComponent(addNo)}/depart`, payload),
  reissueReceipt: (receiptNo: string, payload: Record<string, any> = {}) =>
    post(`/receipts/${encodeURIComponent(receiptNo)}/reissue`, payload),
}
