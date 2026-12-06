<template>
  <section class="wc-page" data-testid="well-continuation-page">
    <header class="page-head">
      <div>
        <h2>换井续接联 · 停旧启新井次测序</h2>
        <p class="page-desc">
          同一地块 {{ snap?.case?.plot_no ?? 'PLOT-WC-01' }}（{{ snap?.case?.plot_name ?? '换井续接示范地块' }}）：
          把实际测井档案、第 8 轮旧井超标样、第 9 轮新井已领例行任务、停采通知与同一加测号串成一条可复盘的续接链。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/monitor_well" data-testid="goto-monitor-well">监测井管理页</RouterLink>
        <RouterLink class="btn" to="/groundwater_test" data-testid="goto-gw-test">地下水检测页</RouterLink>
        <button class="btn" type="button" data-testid="wc-refresh" :disabled="loading" @click="reload">
          {{ loading ? '刷新中…' : '刷新状态' }}
        </button>
        <button class="btn primary" type="button" data-testid="wc-replay" :disabled="!!busy" @click="runReplay">
          {{ busy === 'replay' ? '演练中…' : '一键标准演练' }}
        </button>
        <button class="btn ghost" type="button" data-testid="wc-reset" :disabled="!!busy" @click="runReset">重置场景</button>
      </div>
    </header>

    <div v-if="banner" class="wc-banner" :class="banner.kind" data-testid="wc-banner">
      <span>{{ banner.text }}</span>
      <button class="link" type="button" @click="banner = null">关闭</button>
    </div>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">换井续接联</span>
        <strong class="stat-value">{{ link?.link_no ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">续接状态</span>
        <strong class="stat-value">
          <span class="badge" :class="link?.status === '已核销' ? 'ok' : 'warn'">{{ link?.status ?? '—' }}</span>
        </strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">第8轮旧样落库</span>
        <strong class="stat-value">{{ r8Sample ? '已落库' : '待补录' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">加测任务（同一加测号）</span>
        <strong class="stat-value">{{ add?.task_status ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">原回执</span>
        <strong class="stat-value">
          <span class="badge" :class="receipt?.status === '已补发' ? 'ok' : 'hold'">{{ receipt?.status ?? '—' }}</span>
        </strong>
      </article>
    </div>

    <!-- 验收不变量看板 -->
    <section class="wc-card" data-testid="wc-checks-card">
      <div class="wc-card-head">
        <h3>业务不变量自检（随操作实时计算）</h3>
        <span class="wc-muted">共 {{ checks.length }} 项，通过 {{ passedChecks }} 项</span>
      </div>
      <div class="check-grid">
        <div
          v-for="item in checks"
          :key="item.key"
          class="check-item"
          :class="item.pass ? 'pass' : 'fail'"
          :data-testid="`wc-check-${item.key}`"
          :data-pass="String(!!item.pass)"
        >
          <span class="check-icon">{{ item.pass ? '✓' : '○' }}</span>
          <div>
            <div class="check-label">{{ item.label }}</div>
            <div class="check-detail">{{ item.detail }}</div>
          </div>
        </div>
      </div>
    </section>

    <!-- 井次测序链 -->
    <section class="wc-card" data-testid="wc-chain-card">
      <div class="wc-card-head">
        <h3>井次测序链：实际测井 + 监测轮次续接</h3>
        <span class="wc-muted">轮次沿同一测序序列延续，物理井身份随采样时刻固化</span>
      </div>
      <div class="chain">
        <div v-for="p in priorRounds" :key="p.round_ref" class="chain-chip archived" :title="`${p.well_no} ${p.sampling_time}`">
          R{{ p.sequence }}<br /><small>{{ p.well_no }}</small>
        </div>
        <div class="chain-arrow">→</div>
        <div class="chain-node old" data-testid="wc-chain-r8">
          <div class="chain-node-title">第 8 轮 · 旧井</div>
          <div class="chain-node-code">{{ r8?.round_ref }}</div>
          <div>物理井：<b>{{ link?.old_well_no }}</b></div>
          <div>采样时间：{{ r8?.sampling_time }}</div>
          <div>样品：{{ r8?.sample_no }}（{{ r8Sample ? '已落库' : '凭证待补传' }}）</div>
          <div>状态：<span class="badge danger">迟到超标</span>
            <span class="badge" :class="r8?.write_off_status === '已核销' ? 'ok' : 'warn'">{{ r8?.write_off_status }}</span>
          </div>
        </div>
        <div class="chain-arrow">续接 →</div>
        <div class="chain-node new" data-testid="wc-chain-r9">
          <div class="chain-node-title">第 9 轮 · 新井（例行，已领用）</div>
          <div class="chain-node-code">{{ r9?.round_ref }}</div>
          <div>物理井：<b>{{ link?.new_well_no }}</b></div>
          <div>计划采样：{{ r9?.sampling_time }}</div>
          <div>领用单：{{ r9?.requisition_no }}</div>
          <div>状态：<span class="badge ok">已领用 · 保留新井</span></div>
        </div>
      </div>
    </section>

    <div class="wc-grid">
      <!-- 续接联 + 核销 -->
      <section class="wc-card" data-testid="wc-link-card">
        <div class="wc-card-head"><h3>换井续接联</h3>
          <span class="badge" :class="link?.status === '已核销' ? 'ok' : 'warn'" data-testid="wc-link-status">{{ link?.status }}</span>
        </div>
        <dl class="kv">
          <dt>续接联编号</dt><dd data-testid="wc-link-no">{{ link?.link_no }}</dd>
          <dt>地块</dt><dd>{{ link?.plot_no }} · {{ snap?.case?.plot_name }}</dd>
          <dt>旧井 → 新井</dt><dd><b>{{ link?.old_well_no }}</b> → <b>{{ link?.new_well_no }}</b></dd>
          <dt>轮次续接</dt><dd>第 {{ link?.old_round_sequence }} 轮（旧井）→ 第 {{ link?.new_round_sequence }} 轮（新井例行）</dd>
          <dt>关联通知/超标/加测/回执</dt>
          <dd class="mono">{{ link?.stop_notice_no }}<br />{{ link?.exceed_no }} · {{ link?.add_no }} · {{ link?.receipt_no }}</dd>
          <dt>生成</dt><dd>{{ link?.generated_at }} · {{ link?.generated_by }}</dd>
          <dt>核销信息</dt>
          <dd v-if="link?.write_off_at">{{ link.write_off_at }} · {{ link.write_off_by }}<br />{{ link.write_off_remark }}</dd>
          <dd v-else class="wc-muted">尚未核销</dd>
        </dl>
        <ul class="rule-list">
          <li v-for="(rule, i) in link?.continuity_rules ?? []" :key="i">{{ rule }}</li>
        </ul>
        <div class="wc-action-row">
          <input v-model="writeOffOperator" class="wc-input" data-testid="wc-write-off-operator" placeholder="核销人" />
          <button
            class="btn primary"
            type="button"
            data-testid="wc-write-off-link"
            :disabled="!!busy || link?.status === '已核销'"
            @click="writeOffLink"
          >
            {{ link?.status === '已核销' ? '续接联已核销' : '监测井管理页核销续接联' }}
          </button>
        </div>
      </section>

      <!-- 监测井档案与实际测井 -->
      <section class="wc-card" data-testid="wc-wells-card">
        <div class="wc-card-head"><h3>监测井档案与实际测井</h3></div>
        <div class="well-grid">
          <article v-for="w in snap?.wells ?? []" :key="w.well_no" class="well-card" :data-testid="`wc-well-${w.well_no}`">
            <div class="well-title">
              <b>{{ w.well_no }}</b>
              <span class="badge" :class="w.well_role === 'old' ? (w.status === '已停采' ? 'hold' : 'danger') : 'ok'">{{ w.status }}</span>
            </div>
            <div class="wc-muted">{{ w.well_name }}</div>
            <dl class="kv compact">
              <dt>井深</dt><dd>{{ w.well_depth }}</dd>
              <dt>成井日期</dt><dd>{{ w.completed_at }}</dd>
              <dt>测井日期/人</dt><dd>{{ w.logging?.['测井日期'] }} / {{ w.logging?.['测井人'] }}</dd>
              <dt>滤水管段/水位</dt><dd>{{ w.logging?.['滤水管段'] }} / {{ w.logging?.['静止水位'] }}</dd>
              <dt>测井结论</dt><dd>{{ w.logging?.['测井结论'] }}</dd>
              <dt>管理人</dt><dd>{{ w.manager }}</dd>
            </dl>
            <button
              v-if="w.well_role === 'old'"
              class="btn"
              type="button"
              data-testid="wc-confirm-stop"
              :disabled="!!busy || notice?.effective_status === '已生效'"
              @click="confirmOldWellStop"
            >
              {{ notice?.effective_status === '已生效' ? '旧井停采已生效' : '确认旧井停采生效' }}
            </button>
          </article>
        </div>
      </section>

      <!-- 凭证补录 -->
      <section class="wc-card" data-testid="wc-voucher-card">
        <div class="wc-card-head"><h3>第 8 轮旧样补录 · 现场采样凭证</h3>
          <span class="wc-muted">凭证号/内容指纹去重，物理井与采样时间不可改</span>
        </div>
        <div class="voucher-form">
          <label><span>凭证号</span><input v-model="voucherForm.voucher_no" data-testid="wc-vf-voucher" /></label>
          <label><span>样品编号</span><input v-model="voucherForm.sample_no" data-testid="wc-vf-sample" /></label>
          <label><span>物理井编号</span><input v-model="voucherForm.well_no" data-testid="wc-vf-well" /></label>
          <label><span>轮次</span><input v-model.number="voucherForm.round_sequence" type="number" data-testid="wc-vf-round" /></label>
          <label><span>采样时间</span><input v-model="voucherForm.sampling_time" data-testid="wc-vf-time" /></label>
          <label><span>采样人</span><input v-model="voucherForm.sampler" data-testid="wc-vf-sampler" /></label>
          <label><span>检测项目</span><input v-model="voucherForm.item" /></label>
          <label><span>检出值</span><input v-model="voucherForm.value" /></label>
          <label><span>标准</span><input v-model="voucherForm.standard" /></label>
          <label><span>判定</span><input v-model="voucherForm.conclusion" data-testid="wc-vf-conclusion" /></label>
          <label><span>超标号</span><input v-model="voucherForm.exceed_no" /></label>
        </div>
        <div class="wc-action-row wrap">
          <button class="btn primary" type="button" data-testid="wc-upload-voucher" :disabled="!!busy" @click="uploadCanonical">
            补传凭证并让第8轮超标样落库
          </button>
          <button class="btn" type="button" data-testid="wc-reupload-voucher" :disabled="!!busy" @click="uploadSameAgain">
            同一凭证重复补传（验证只计一次）
          </button>
          <button class="btn ghost" type="button" data-testid="wc-parallel-voucher" :disabled="!!busy" @click="uploadParallelSameTime">
            另一口井同一时刻采样（单独留档）
          </button>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead><tr><th>凭证号</th><th>样品</th><th>物理井</th><th>轮次</th><th>采样时间</th><th>判定</th><th>核销</th></tr></thead>
            <tbody>
              <tr v-for="s in samples" :key="s.sample_no" :data-testid="`wc-sample-${s.sample_no}`">
                <td>{{ s.voucher_no }}</td><td class="mono">{{ s.sample_no }}</td>
                <td><b>{{ s.well_no }}</b></td><td>第{{ s.round_sequence }}轮</td>
                <td>{{ s.sampling_time }}</td><td>{{ s.conclusion }}</td><td>{{ s.write_off_status }}</td>
              </tr>
              <tr v-if="!samples.length"><td colspan="7" class="empty-state">尚无落库样品，请先补传第8轮凭证</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 停采通知 -->
      <section class="wc-card" data-testid="wc-stop-card">
        <div class="wc-card-head"><h3>旧井停采通知（监测井管理科收件）</h3>
          <span class="badge" :class="notice?.effective_status === '已生效' ? 'hold' : 'warn'" data-testid="wc-notice-status">{{ notice?.effective_status }}</span>
        </div>
        <dl class="kv">
          <dt>通知编号</dt><dd class="mono">{{ notice?.notice_no }}</dd>
          <dt>批准状态</dt><dd>{{ notice?.approval_status }}（{{ notice?.approval_no }}，{{ notice?.approved_at }}）</dd>
          <dt>批准单位</dt><dd>{{ notice?.approved_by }}</dd>
          <dt>涉及旧井</dt><dd>{{ notice?.well_no }} → 接替井 {{ notice?.successor_well_no }}</dd>
          <dt>生效确认</dt><dd>{{ notice?.effective_at ? `${notice.effective_at} · ${notice.confirm_by}（${notice.confirm_source}）` : '待外业领取加测时一并确认 / 管理页手动确认' }}</dd>
          <dt>生效条款</dt><dd>{{ notice?.effective_clause }}</dd>
        </dl>
      </section>

      <!-- 加测任务 -->
      <section class="wc-card wide" data-testid="wc-add-card">
        <div class="wc-card-head"><h3>新一轮加测（同一加测号全程续办）</h3>
          <span class="badge" :class="add?.task_status === '已领取' ? 'ok' : 'warn'" data-testid="wc-add-status">{{ add?.task_status }}</span>
        </div>
        <dl class="kv">
          <dt>加测号</dt><dd class="mono" data-testid="wc-add-no">{{ add?.add_no }}</dd>
          <dt>同一超标号</dt><dd class="mono">{{ add?.exceed_no }}（源自第 {{ add?.origin_round_sequence }} 轮 {{ add?.origin_sample_no }}，原井 {{ add?.origin_well_no }}）</dd>
          <dt>请求状态</dt><dd>{{ add?.request_status }} · 收件 {{ add?.request_received_at }}（{{ add?.request_channel }}）</dd>
          <dt>领取信息</dt>
          <dd v-if="add?.claim">{{ add.claim.claimed_at }} · {{ add.claim.claimed_by }}
            <span v-if="add.claim.stop_confirmed_together" class="badge ok">领取同时确认停采</span></dd>
          <dd v-else class="wc-muted">尚未领取；同一超标号仅一份可领取任务</dd>
          <dt>续接承担井</dt>
          <dd>
            <b data-testid="wc-bearing-well">{{ add?.bearing_well_no ?? '待领取/停采确认后解析' }}</b>
            <span v-if="add?.bearing_reason" class="wc-muted">—— {{ add.bearing_reason }}</span>
          </dd>
          <dt>出发状态</dt><dd>{{ add?.departure?.status }}<span v-if="add?.departure?.departure_well_no"> · {{ add.departure.departure_well_no }} @ {{ add.departure.departed_at }}</span></dd>
        </dl>
        <div class="wc-action-row wrap">
          <input v-model="claimer" class="wc-input" data-testid="wc-claimer" placeholder="领取外业员" />
          <label class="check-line"><input type="checkbox" v-model="confirmStop" data-testid="wc-claim-confirm-stop" /> 领取同时确认旧井停采</label>
          <button class="btn primary" type="button" data-testid="wc-claim-add" :disabled="!!busy || add?.task_status === '已领取'" @click="claimAdd">
            {{ add?.task_status === '已领取' ? '加测已领取（仅一次）' : '外业领取加测（一次）' }}
          </button>
          <button class="btn" type="button" data-testid="wc-eligibility" :disabled="!!busy" @click="runEligibility">检查当前谁有资格出发</button>
          <button class="btn primary" type="button" data-testid="wc-depart" :disabled="!!busy || !qualification?.can_depart" @click="departAdd">登记出发</button>
        </div>
        <div v-if="qualification" class="qual-panel" data-testid="wc-qualification">
          <div class="qual-title">出发资格核验（凭原回执 {{ qualification.receipt_no }} 追溯原安排）</div>
          <div class="qual-grid">
            <div class="qual-box">
              <div class="qual-label">原安排（原回执）</div>
              <div>计划井：<b>{{ qualification.original_arrangement?.plan_well_no }}</b>（{{ qualification.original_arrangement?.planned_departure_at }}）</div>
              <div>队伍：{{ qualification.original_arrangement?.field_team }} · {{ qualification.original_arrangement?.field_worker }}</div>
              <div class="qual-verdict" :class="qualification.original_plan_departable ? 'ok' : 'bad'">
                {{ qualification.original_plan_departable ? '原安排仍可按原井出发' : '原安排已不可执行：旧井停采生效' }}
              </div>
            </div>
            <div class="qual-box">
              <div class="qual-label">当前资格井</div>
              <div v-for="w in qualification.eligible_wells ?? []" :key="w.well_no" class="elig-row">
                <span class="badge" :class="w.eligible ? 'ok' : 'hold'">{{ w.eligible ? '有资格' : '无资格' }}</span>
                <b>{{ w.well_no }}</b>：{{ w.reason }}
              </div>
              <div class="qual-verdict" :class="qualification.can_depart ? 'ok' : 'bad'" data-testid="wc-can-depart">
                {{ qualification.summary }}
              </div>
            </div>
          </div>
          <div class="round-integrity">
            轮次完整性：实际送回旧样保留
            <b>{{ qualification.round_integrity?.r8_sample_no }}</b> @ {{ qualification.round_integrity?.r8_well_no }} · 第{{ qualification.round_integrity?.r8_round }}轮 ·
            {{ qualification.round_integrity?.r8_sampling_time }}；新井第9轮例行单重复数 =
            <b data-testid="wc-r9-dup">{{ qualification.round_integrity?.r9_duplicate_orders }}</b>
          </div>
        </div>
      </section>

      <!-- 回执 -->
      <section class="wc-card" data-testid="wc-receipt-card">
        <div class="wc-card-head"><h3>检测上传接收回执（原回执）</h3>
          <span class="badge" :class="receipt?.status === '已补发' ? 'ok' : 'hold'" data-testid="wc-receipt-status">{{ receipt?.status }}</span>
        </div>
        <dl class="kv">
          <dt>回执号</dt><dd class="mono" data-testid="wc-receipt-no">{{ receipt?.receipt_no }}（补发不变号）</dd>
          <dt>暂扣原因</dt><dd>{{ receipt?.hold_reason }}</dd>
          <dt>生成 / 补发</dt><dd>{{ receipt?.created_at }} / {{ receipt?.reissued_at ?? '—' }}</dd>
          <dt>原出发安排</dt>
          <dd>
            {{ receipt?.original_arrangement?.plan_well_no }} · {{ receipt?.original_arrangement?.planned_departure_at }} ·
            {{ receipt?.original_arrangement?.field_team }}（{{ receipt?.original_arrangement?.field_worker }}）<br />
            <span class="wc-muted">{{ receipt?.original_arrangement?.arrangement_note }}</span>
          </dd>
        </dl>
        <div class="wc-action-row">
          <button class="btn primary" type="button" data-testid="wc-reissue-receipt" :disabled="!!busy || receipt?.status === '已补发'" @click="reissueReceipt">
            {{ receipt?.status === '已补发' ? '回执已补发（同号）' : '补发检测回执' }}
          </button>
        </div>
        <div class="trace-list">
          <div v-for="(e, i) in receipt?.events ?? []" :key="i" class="trace-item">
            <span class="trace-at">{{ e.at }}</span><span>{{ e.message }}</span>
          </div>
        </div>
      </section>

      <!-- 审计事件 -->
      <section class="wc-card wide" data-testid="wc-events-card">
        <div class="wc-card-head"><h3>全程留痕（复盘时间线）</h3><span class="wc-muted">{{ events.length }} 条事件</span></div>
        <div class="event-list">
          <div v-for="(e, i) in events" :key="`${e.at}-${i}`" class="event-row" :data-testid="`wc-event-${i}`">
            <span class="event-at">{{ e.at }}</span>
            <span class="event-actor">{{ e.actor }}</span>
            <span class="event-msg">{{ e.message }}</span>
          </div>
        </div>
      </section>

      <!-- 演练步骤 -->
      <section v-if="flowSteps.length" class="wc-card wide" data-testid="wc-flow-steps">
        <div class="wc-card-head"><h3>标准演练步骤结果</h3></div>
        <ol class="flow-steps">
          <li v-for="(s, i) in flowSteps" :key="i" :class="s.ok ? 'ok' : 'fail'">
            <span>{{ s.ok ? '✓' : '✗' }}</span> {{ s.step }} —— {{ s.message }}
            <span v-if="s.can_depart !== undefined" class="wc-muted">（可出发={{ String(s.can_depart) }}，承担井={{ s.departure_well }}）</span>
          </li>
        </ol>
      </section>
    </div>

    <footer class="page-foot">
      <span>换井续接联专项 · 接口前缀 /api/well-continuation（兼容 /api/well_continuation 等别名）</span>
      <span v-if="loading" class="wc-muted">加载中…</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { continuationApi, type WcSnapshot } from '@/api/continuation'

const snap = ref<WcSnapshot | null>(null)
const loading = ref(false)
const busy = ref('')
const banner = ref<{ kind: 'ok' | 'error'; text: string } | null>(null)
const flowSteps = ref<Array<Record<string, any>>>([])
const qualification = ref<Record<string, any> | null>(null)

const writeOffOperator = ref('监测井管理科')
const claimer = ref('林野（外业一组）')
const confirmStop = ref(true)

const voucherForm = reactive({
  voucher_no: 'VC-20261128-R8-OLD01',
  sample_no: 'GW-S-2026-R8-01',
  well_no: 'MW-OLD-01',
  round_sequence: 8,
  sampling_time: '2026-11-28T08:30:00',
  sampler: '郑海峰',
  item: '总砷',
  value: '0.12 mg/L',
  standard: '0.01 mg/L',
  conclusion: '超标',
  exceed_no: 'EXC-GW-2026-R8-01',
  lab_report_no: 'LAB-GW-20261205-AS08',
  uploader: '郑海峰',
  remark: '第8轮迟到样现场凭证补录',
})

const link = computed<Record<string, any> | null>(() => snap.value?.links?.[0] ?? null)
const notice = computed<Record<string, any> | null>(() => snap.value?.stop_notices?.[0] ?? null)
const add = computed<Record<string, any> | null>(() => snap.value?.add_tests?.[0] ?? null)
const receipt = computed<Record<string, any> | null>(() => snap.value?.receipts?.[0] ?? null)
const r8 = computed<Record<string, any> | null>(
  () => snap.value?.rounds?.find((r: Record<string, any>) => r.round_ref === link.value?.old_round_ref) ?? null,
)
const r9 = computed<Record<string, any> | null>(
  () => snap.value?.rounds?.find((r: Record<string, any>) => r.round_ref === link.value?.new_round_ref) ?? null,
)
const r8Sample = computed<Record<string, any> | null>(
  () => snap.value?.samples?.find((s: Record<string, any>) => s.sample_no === 'GW-S-2026-R8-01') ?? null,
)
const samples = computed<Array<Record<string, any>>>(() => snap.value?.samples ?? [])
const priorRounds = computed<Array<Record<string, any>>>(() => snap.value?.prior_rounds ?? [])
const events = computed<Array<Record<string, any>>>(() => [...(snap.value?.events ?? [])].reverse())
const checks = computed<Array<Record<string, any>>>(() =>
  Object.entries(snap.value?.checks ?? {}).map(([key, value]) => ({ key, ...(value as Record<string, any>) })),
)
const passedChecks = computed(() => checks.value.filter((c) => c.pass).length)

async function reload() {
  loading.value = true
  try {
    snap.value = await continuationApi.scenario()
  } catch (error) {
    banner.value = { kind: 'error', text: error instanceof Error ? error.message : '场景读取失败' }
  } finally {
    loading.value = false
  }
}

async function refreshQualification() {
  if (!add.value?.add_no) return
  try {
    const result = await continuationApi.viewEligibility(String(add.value.add_no))
    qualification.value = (result as any).qualification ?? null
  } catch {
    qualification.value = null
  }
}

async function act(key: string, fn: () => Promise<Record<string, any>>) {
  if (busy.value) return
  busy.value = key
  banner.value = null
  try {
    const result = await fn()
    if (result?.message) banner.value = { kind: 'ok', text: String(result.message) }
    if (Array.isArray(result?.steps)) flowSteps.value = result.steps
    await reload()
    await refreshQualification()
    return result
  } catch (error) {
    banner.value = { kind: 'error', text: error instanceof Error ? error.message : '操作失败' }
    return null
  } finally {
    busy.value = ''
  }
}

function canonicalVoucherPayload() {
  return { ...voucherForm, round_kind: '例行', source: '现场采样凭证补录' }
}

function uploadCanonical() {
  return act('upload', () => continuationApi.uploadVoucher(canonicalVoucherPayload()))
}

function uploadSameAgain() {
  return act('reupload', () => continuationApi.uploadVoucher(canonicalVoucherPayload()))
}

function uploadParallelSameTime() {
  return act('parallel', () =>
    continuationApi.uploadVoucher({
      voucher_no: 'VC-20261128-SAMETIME-NEW01',
      sample_no: 'GW-S-2026-R8-SAMETIME-02',
      well_no: 'MW-NEW-01',
      round_sequence: 8,
      round_kind: '同期比对',
      sampling_time: '2026-11-28T08:30:00',
      sampler: '林野',
      item: '氨氮',
      value: '0.18 mg/L',
      standard: '0.50 mg/L',
      conclusion: '达标',
      uploader: '林野',
      source: '同一时刻他井实际采样凭证',
      remark: '验证同一时刻不同物理井分别留档、不去重合并',
    }),
  )
}

function writeOffLink() {
  if (!link.value) return
  return act('writeoff', () =>
    continuationApi.writeOffLink(String(link.value!.link_no), { operator: writeOffOperator.value }),
  )
}

function confirmOldWellStop() {
  if (!notice.value) return
  return act('stop', () =>
    continuationApi.confirmStop(String(notice.value!.notice_no), { operator: claimer.value, source: '换井续接联页·监测井管理' }),
  )
}

function claimAdd() {
  if (!add.value) return
  return act('claim', () =>
    continuationApi.claimAdd(String(add.value!.add_no), {
      claimer: claimer.value,
      confirm_stop: confirmStop.value,
    }),
  )
}

function runEligibility() {
  if (!add.value) return
  return act('elig', () => continuationApi.eligibility(String(add.value!.add_no)))
}

function departAdd() {
  if (!add.value) return
  return act('depart', () => continuationApi.depart(String(add.value!.add_no), { operator: claimer.value }))
}

function reissueReceipt() {
  if (!receipt.value) return
  return act('reissue', () => continuationApi.reissueReceipt(String(receipt.value!.receipt_no)))
}

function runReplay() {
  flowSteps.value = []
  return act('replay', () => continuationApi.replay())
}

function runReset() {
  if (!window.confirm('确定把换井续接联场景重置为初始种子状态吗？')) return
  flowSteps.value = []
  qualification.value = null
  return act('reset', () => continuationApi.reset())
}

onMounted(async () => {
  await reload()
  await refreshQualification()
})
</script>

<style scoped>
.wc-page { display: block; }
.wc-banner { display: flex; justify-content: space-between; gap: 12px; align-items: center; border-radius: 10px; padding: 10px 14px; margin: 10px 0 14px; font-size: 13px; border: 1px solid var(--border); background: #fff; }
.wc-banner.ok { border-color: #9cc7a7; background: #eef7f0; color: #1d5c34; }
.wc-banner.error { border-color: #e3a39c; background: #fdf1ef; color: #b42318; }
.wc-card { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; margin-bottom: 14px; }
.wc-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; align-items: start; }
.wc-card.wide { grid-column: 1 / -1; }
.wc-card-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.wc-card-head h3 { margin: 0; font-size: 16px; color: #234036; }
.wc-muted { color: var(--muted); font-size: 12px; }
.mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; font-size: 12px; word-break: break-all; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 12px; line-height: 1.7; background: #eef2f0; color: #41544b; white-space: nowrap; }
.badge.ok { background: #e3f3e8; color: #1d6b3a; }
.badge.warn { background: #fdf3e0; color: #9a6208; }
.badge.hold { background: #f3e8e8; color: #9b2c22; }
.badge.danger { background: #fde7e4; color: #b42318; }
.check-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 8px; }
.check-item { display: flex; gap: 10px; border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; background: #fbfcfb; }
.check-item.pass { border-color: #b7d8c0; background: #f4faf6; }
.check-item.fail { border-color: #ecc3bd; background: #fdf6f5; }
.check-icon { font-weight: 700; font-size: 16px; line-height: 1.4; }
.check-item.pass .check-icon { color: #1d6b3a; }
.check-item.fail .check-icon { color: #b42318; }
.check-label { font-size: 13px; font-weight: 700; }
.check-detail { font-size: 12px; color: var(--muted); margin-top: 2px; line-height: 1.5; }
.chain { display: flex; align-items: stretch; gap: 8px; overflow-x: auto; padding-bottom: 6px; }
.chain-chip { flex: 0 0 auto; width: 58px; border: 1px solid var(--border); border-radius: 8px; text-align: center; padding: 8px 4px; font-size: 13px; background: #f4f6f4; }
.chain-chip.archived { opacity: 0.75; }
.chain-chip small { color: var(--muted); font-size: 10px; }
.chain-arrow { align-self: center; color: #7a8d84; font-size: 18px; flex: 0 0 auto; }
.chain-node { flex: 1 1 320px; min-width: 300px; border-radius: 10px; padding: 12px 14px; font-size: 13px; line-height: 1.9; border: 1px solid var(--border); }
.chain-node.old { background: #fdf3f1; border-color: #e6b8b0; }
.chain-node.new { background: #f0f7f2; border-color: #a9cfb6; }
.chain-node-title { font-weight: 800; font-size: 14px; margin-bottom: 2px; }
.chain-node-code { font-family: monospace; font-size: 11px; color: var(--muted); }
.kv { display: grid; grid-template-columns: 132px 1fr; gap: 6px 12px; margin: 0 0 10px; font-size: 13px; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; min-width: 0; line-height: 1.6; }
.kv.compact { grid-template-columns: 92px 1fr; gap: 3px 10px; font-size: 12px; }
.rule-list { margin: 6px 0 12px; padding-left: 18px; font-size: 12.5px; line-height: 1.8; color: #33483f; }
.wc-action-row { display: flex; gap: 8px; align-items: center; margin-top: 10px; flex-wrap: nowrap; }
.wc-action-row.wrap { flex-wrap: wrap; }
.wc-input { min-height: 38px; border: 1px solid #9eafa4; border-radius: 6px; padding: 6px 10px; font: inherit; min-width: 150px; }
.check-line { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; white-space: nowrap; }
.well-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 10px; }
.well-card { border: 1px solid var(--border); border-radius: 10px; padding: 12px; background: #fbfcfb; display: flex; flex-direction: column; gap: 6px; }
.well-title { display: flex; justify-content: space-between; align-items: center; font-size: 15px; }
.voucher-form { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px 10px; margin-bottom: 10px; }
.voucher-form label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; color: var(--muted); }
.voucher-form input { border: 1px solid #9eafa4; border-radius: 6px; padding: 7px 9px; font: inherit; }
.qual-panel { margin-top: 12px; border: 1px solid #bcd4c4; background: #f5faf7; border-radius: 10px; padding: 12px 14px; }
.qual-title { font-weight: 700; font-size: 13.5px; margin-bottom: 8px; color: #1d5c34; }
.qual-grid { display: grid; grid-template-columns: 1fr 1.4fr; gap: 12px; }
.qual-box { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: #fff; font-size: 12.5px; line-height: 1.8; }
.qual-label { font-weight: 700; color: #344e40; margin-bottom: 4px; }
.qual-verdict { margin-top: 6px; font-weight: 700; }
.qual-verdict.ok { color: #1d6b3a; }
.qual-verdict.bad { color: #b42318; }
.elig-row { display: flex; gap: 6px; align-items: flex-start; margin-bottom: 4px; }
.round-integrity { margin-top: 8px; font-size: 12.5px; color: #33483f; border-top: 1px dashed var(--border); padding-top: 8px; }
.trace-list { margin-top: 10px; border-top: 1px dashed var(--border); padding-top: 8px; }
.trace-item { display: flex; gap: 10px; font-size: 12px; line-height: 1.7; color: #33483f; }
.trace-at { color: var(--muted); font-family: monospace; flex: 0 0 auto; }
.event-list { max-height: 320px; overflow-y: auto; border: 1px solid var(--border); border-radius: 8px; }
.event-row { display: grid; grid-template-columns: 150px 130px 1fr; gap: 8px; padding: 7px 12px; font-size: 12.5px; border-bottom: 1px solid #eef1ef; }
.event-row:last-child { border-bottom: 0; }
.event-at { font-family: monospace; color: var(--muted); }
.event-actor { color: #344e40; font-weight: 600; }
.flow-steps { margin: 0; padding-left: 0; list-style: none; }
.flow-steps li { padding: 7px 10px; border-radius: 8px; margin-bottom: 6px; font-size: 13px; line-height: 1.6; }
.flow-steps li.ok { background: #f0f7f2; color: #1d5c34; }
.flow-steps li.fail { background: #fdf1ef; color: #b42318; }
@media (max-width: 1100px) {
  .wc-grid { grid-template-columns: 1fr; }
  .qual-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .kv { grid-template-columns: 1fr; }
  .kv dt { margin-top: 4px; }
  .wc-action-row { flex-wrap: wrap; }
  .event-row { grid-template-columns: 1fr; gap: 2px; }
}
</style>
