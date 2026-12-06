"""换井续接联专项场景种子数据。

同一地块 PLOT-WC-01 上的“停旧井 / 启新井”复盘场景，编号与业务口径固定，
供换井续接联工作流、前端页面和验收脚本共用。

叙事锚点（今天 = 2026-12-06）：
  * 旧井 MW-OLD-01 承担第 1–8 轮例行监测，第 8 轮样品 2026-11-28 采样、迟到后报总砷超标；
  * 新井 MW-NEW-01 于 2026-10 成井，第 9 轮例行任务已于 2026-12-03 被外业领用（必须保留）；
  * 检测上传的接收回执 RCP-GW-2026-R8-EXC01 处于“暂扣/暂停发送”，但原安排可查；
  * 监测井管理科同时收到已批准的旧井停采通知 STOP-MW-OLD-01-20261205
    和同一超标号 EXC-GW-2026-R8-01 的加测请求 ADD-GW-2026-R8X-01；
  * 第 8 轮现场采样凭证尚未补传落库（补录动作是流程第一步）。
"""
from __future__ import annotations

from typing import Any


def build_seed() -> dict[str, Any]:
    """返回一份全新的场景快照（每次调用都是独立字面量，可直接深改）。"""
    return {
        "version": 1,
        "case": {
            "case_no": "WSC-2026-1206-01",
            "title": "旧井 MW-OLD-01 停采与新井 MW-NEW-01 第 8→9 轮井次续接",
            "plot_no": "PLOT-WC-01",
            "plot_name": "江城化工园区A区下游地下水监测地块（换井续接示范）",
            "plot_location": "江城化工园区 A 区下游，旧井场与接替新井相距 42m",
            "anchor_date": "2026-12-06",
            "receipt_paused": True,
            "pause_reason": "换井复盘窗口期，检测上传接收回执暂停发送，回执原件与原安排保留可查",
            "created_at": "2026-12-06T08:30:00",
            "owner_department": "江城市自然资源局监测井管理科",
        },
        # 实际监测井档案（含实际测井/成井记录），续接联据此关联物理井
        "wells": [
            {
                "well_no": "MW-OLD-01",
                "well_name": "A区下游旧监测井（停采井）",
                "plot_no": "PLOT-WC-01",
                "well_role": "old",
                "status": "运行中",
                "abnormal": True,
                "well_depth": "32m",
                "completed_at": "2025-05-18",
                "logging": {
                    "测井日期": "2025-05-20",
                    "测井单位": "江城市水文地质工程地质队",
                    "井径": "110mm",
                    "滤水管段": "18-30m",
                    "静止水位": "9.6m",
                    "测井人": "吴刚",
                    "测井结论": "井管完好，2026-11 第8轮采样后井管结垢加重，批准停采换井",
                },
                "manager": "吴刚",
                "rounds_completed": 8,
                "remark": "第1-8轮例行地下水监测均在本物理井完成；第8轮总砷超标，停采通知已批准待现场确认生效",
            },
            {
                "well_no": "MW-NEW-01",
                "well_name": "A区下游接替新监测井",
                "plot_no": "PLOT-WC-01",
                "well_role": "new",
                "status": "运行中",
                "abnormal": False,
                "well_depth": "35m",
                "completed_at": "2026-10-12",
                "logging": {
                    "测井日期": "2026-10-14",
                    "测井单位": "江城市水文地质工程地质队",
                    "井径": "110mm",
                    "滤水管段": "20-32m",
                    "静止水位": "8.9m",
                    "测井人": "吴刚",
                    "测井结论": "新井成井洗井合格，层位与旧井一致，可承接第9轮起监测序列",
                },
                "manager": "吴刚",
                "rounds_completed": 0,
                "remark": "换井续接新井：第9轮例行任务已被外业领用；第8轮超标加测在旧井停采生效后由本井续担",
            },
        ],
        # 换井续接联（聚合根）：把物理井、测井记录、监测轮次、停采通知、超标号、加测号串成一条链
        "links": [
            {
                "link_no": "WCL-2026-R8R9-01",
                "title": "换井续接联：MW-OLD-01 第8轮 → MW-NEW-01 第9轮",
                "plot_no": "PLOT-WC-01",
                "old_well_no": "MW-OLD-01",
                "new_well_no": "MW-NEW-01",
                "old_round_sequence": 8,
                "new_round_sequence": 9,
                "old_round_ref": "ROUND-MW-OLD-01-R08",
                "new_round_ref": "ROUND-MW-NEW-01-R09",
                "stop_notice_no": "STOP-MW-OLD-01-20261205",
                "exceed_no": "EXC-GW-2026-R8-01",
                "add_no": "ADD-GW-2026-R8X-01",
                "receipt_no": "RCP-GW-2026-R8-EXC01",
                "status": "待核销",
                "generated_at": "2026-12-06T08:40:00",
                "generated_by": "监测井管理科",
                "write_off_at": None,
                "write_off_by": None,
                "write_off_remark": None,
                "reconciled_sample_nos": [],
                "continuity_rules": [
                    "第8轮及以前样品永久归属采样时的物理井 MW-OLD-01 与原采样时间，不得按换井日期改挂 MW-NEW-01",
                    "第9轮例行任务保留已领用的 MW-NEW-01，换井续接不得重复开单",
                    "旧井停采生效后禁止再向 MW-OLD-01 派发新样；生效前已采集的第8轮旧样准予核销归档",
                    "第8轮补录超标只触发一份可领取加测任务；停采确认后该加测由续接新井 MW-NEW-01 承担",
                ],
            }
        ],
        # 监测轮次（井次测序）：R1-R7 为旧井已归档序列，R8/R9 为本场景操作轮次
        "prior_rounds": [
            {"sequence": seq, "round_ref": f"ROUND-MW-OLD-01-R{seq:02d}", "well_no": "MW-OLD-01",
             "round_kind": "例行", "sampling_time": f"2026-{4 + (seq - 1) // 2:02d}-{20 + (seq % 2) * 5:02d}T09:00:00",
             "status": "已归档", "sample_no": f"GW-S-2026-R{seq:02d}"}
            for seq in range(1, 8)
        ],
        "rounds": [
            {
                "round_ref": "ROUND-MW-OLD-01-R08",
                "round_label": "第8轮例行采样",
                "well_no": "MW-OLD-01",
                "plot_no": "PLOT-WC-01",
                "sequence": 8,
                "round_kind": "例行",
                "task_status": "迟到已报超标",
                "sample_no": "GW-S-2026-R8-01",
                "expected_voucher_no": "VC-20261128-R8-OLD01",
                "sampling_time": "2026-11-28T08:30:00",
                "sampler": "郑海峰",
                "sample_landed": False,
                "write_off_status": "未核销",
                "link_no": "WCL-2026-R8R9-01",
                "remark": "第8轮样品冷链运输迟到2天，实验室已出具总砷超标报告；现场采样凭证待补传落库",
            },
            {
                "round_ref": "ROUND-MW-NEW-01-R09",
                "round_label": "第9轮例行采样",
                "well_no": "MW-NEW-01",
                "plot_no": "PLOT-WC-01",
                "sequence": 9,
                "round_kind": "例行",
                "task_status": "已领用",
                "sample_no": None,
                "expected_voucher_no": None,
                "sampling_time": "2026-12-07T09:00:00",
                "sampler": "林野",
                "requisition_no": "REQ-R9-MW-NEW-01-20261203",
                "requisition": {
                    "requisition_no": "REQ-R9-MW-NEW-01-20261203",
                    "claimed_by": "林野（外业一组）",
                    "claimed_at": "2026-12-03T10:15:00",
                    "planned_sampling_time": "2026-12-07T09:00:00",
                    "task_note": "新井第9轮例行采样包（总砷、氨氮、六价铬）已领用",
                },
                "sample_landed": False,
                "write_off_status": "不适用",
                "link_no": "WCL-2026-R8R9-01",
                "remark": "第9轮例行任务保留已领新井状态；续接加测是独立加测单，不得把本轮重复开单",
            },
        ],
        # 现场采样凭证台账（补传去重以凭证号/内容指纹为键）
        "vouchers": [],
        # 已落库样品台账（补录的旧样在此固化物理井与采样时间）
        "samples": [],
        # 超标号台账：实验室报告侧已收到超标，样品主数据待凭证补录落库
        "exceedances": [
            {
                "exceed_no": "EXC-GW-2026-R8-01",
                "title": "第8轮旧样总砷超标",
                "sample_no": "GW-S-2026-R8-01",
                "well_no": "MW-OLD-01",
                "round_sequence": 8,
                "round_kind": "例行",
                "item": "总砷",
                "value": "0.12 mg/L",
                "standard": "0.01 mg/L",
                "conclusion": "超标",
                "report_no": "LAB-GW-20261205-AS08",
                "reported_at": "2026-12-05T15:20:00",
                "report_source": "省环境监测中心站（迟到样加急检测）",
                "sample_landed": False,
                "add_no": "ADD-GW-2026-R8X-01",
            }
        ],
        # 检测上传接收回执：原回执保留原始出发安排，当前暂扣、补发后同号续办
        "receipts": [
            {
                "receipt_no": "RCP-GW-2026-R8-EXC01",
                "receipt_type": "检测上传接收回执",
                "exceed_no": "EXC-GW-2026-R8-01",
                "sample_no": "GW-S-2026-R8-01",
                "add_no": "ADD-GW-2026-R8X-01",
                "status": "暂扣",
                "delivery_status": "暂停发送",
                "paused": True,
                "created_at": "2026-12-05T15:25:00",
                "issued_at": None,
                "reissued_at": None,
                "hold_reason": "换井复盘窗口期按管控要求暂停发送检测上传回执；回执记录与原安排完整保留",
                "original_arrangement": {
                    "add_no": "ADD-GW-2026-R8X-01",
                    "arrangement_no": "PLAN-ADD-R8X-ORIG",
                    "plan_well_no": "MW-OLD-01",
                    "plan_well_name": "A区下游旧监测井（停采井）",
                    "plan_round_label": "第8轮超标加测（请求提交时原定由旧井出发）",
                    "planned_departure_at": "2026-12-06T14:00:00",
                    "field_team": "外业一组",
                    "field_worker": "林野",
                    "meeting_point": "化工区A区旧井场",
                    "arrangement_note": "加测请求提交时按旧井常规监测路线安排下午出发；停采确认后该安排需按续接联改挂新井",
                },
                "events": [
                    {"at": "2026-12-05T15:25:00", "kind": "receipt_created_held",
                     "message": "原回执 RCP-GW-2026-R8-EXC01 已生成，因接收回执暂停发送策略暂扣，未外发"}
                ],
            }
        ],
        # 旧井停采通知：已批准，待现场/领取加测时确认生效
        "stop_notices": [
            {
                "notice_no": "STOP-MW-OLD-01-20261205",
                "title": "关于 MW-OLD-01 旧监测井停止采水的通知",
                "plot_no": "PLOT-WC-01",
                "well_no": "MW-OLD-01",
                "well_name": "A区下游旧监测井（停采井）",
                "approval_no": "APV-STOP-20261205-07",
                "approval_status": "已批准",
                "approved_by": "江城市自然资源局监测井管理科",
                "approved_at": "2026-12-05T17:00:00",
                "effective_status": "待确认",
                "effective_at": None,
                "confirm_by": None,
                "confirm_at": None,
                "confirm_source": None,
                "successor_well_no": "MW-NEW-01",
                "link_no": "WCL-2026-R8R9-01",
                "effective_clause": (
                    "本通知经现场确认后生效：生效之日起禁止再向 MW-OLD-01 派发任何新采样任务；"
                    "生效前已采集的第8轮样品仍按原井、原轮次、原采样时间核销归档，检测报告不得改挂新井。"
                ),
            }
        ],
        # 加测请求/任务：同一加测号贯穿“请求 → 唯一可领取任务 → 领取 → 资格核验 → 出发”
        "add_tests": [
            {
                "add_no": "ADD-GW-2026-R8X-01",
                "title": "第8轮总砷超标新一轮加测",
                "plot_no": "PLOT-WC-01",
                "exceed_no": "EXC-GW-2026-R8-01",
                "origin_sample_no": "GW-S-2026-R8-01",
                "origin_well_no": "MW-OLD-01",
                "origin_round_sequence": 8,
                "item": "总砷",
                "request_status": "已提交",
                "request_received_at": "2026-12-05T18:00:00",
                "request_channel": "监测井管理科收件（与停采通知同批到达）",
                "task_status": "待落库触发",
                "claimable": False,
                "created_at": "2026-12-05T18:00:00",
                "claim": None,
                "bearing_well_no": None,
                "bearing_well_name": None,
                "bearing_resolved_at": None,
                "bearing_reason": None,
                "departure": {"status": "未出发", "departed_at": None, "departure_well_no": None, "checked_at": None},
                "receipt_no": "RCP-GW-2026-R8-EXC01",
                "link_no": "WCL-2026-R8R9-01",
                "events": [
                    {"at": "2026-12-05T18:00:00", "kind": "add_request_submitted",
                     "message": "同一超标号 EXC-GW-2026-R8-01 的新一轮加测请求已提交，加测号 ADD-GW-2026-R8X-01"}
                ],
            }
        ],
        "events": [
            {"at": "2026-11-28T08:30:00", "actor": "郑海峰", "kind": "sample_collected",
             "ref": "GW-S-2026-R8-01", "message": "第8轮例行样品在 MW-OLD-01 现场采集，采样时间固化"},
            {"at": "2026-12-02T09:10:00", "actor": "省环境监测中心站", "kind": "sample_late_arrival",
             "ref": "GW-S-2026-R8-01", "message": "迟到样品冷链送达实验室"},
            {"at": "2026-12-05T15:20:00", "actor": "省环境监测中心站", "kind": "exceedance_reported",
             "ref": "EXC-GW-2026-R8-01", "message": "第8轮总砷 0.12 mg/L，超 0.01 mg/L 标准，判定超标"},
            {"at": "2026-12-05T15:25:00", "actor": "系统", "kind": "receipt_held",
             "ref": "RCP-GW-2026-R8-EXC01", "message": "检测上传接收回执暂停发送，回执暂扣待补发"},
            {"at": "2026-12-03T10:15:00", "actor": "林野", "kind": "r9_requisitioned",
             "ref": "REQ-R9-MW-NEW-01-20261203", "message": "新井 MW-NEW-01 第9轮例行采样任务已领用"},
            {"at": "2026-12-05T17:00:00", "actor": "监测井管理科", "kind": "stop_notice_approved",
             "ref": "STOP-MW-OLD-01-20261205", "message": "旧井停采通知已批准，待现场确认生效"},
            {"at": "2026-12-05T18:00:00", "actor": "监测井管理科", "kind": "add_request_received",
             "ref": "ADD-GW-2026-R8X-01", "message": "收到同一超标号的新一轮加测请求"},
            {"at": "2026-12-06T08:40:00", "actor": "监测井管理科", "kind": "link_generated",
             "ref": "WCL-2026-R8R9-01", "message": "生成换井续接联，关联实际测井档案与第8/9轮监测轮次"},
        ],
    }
