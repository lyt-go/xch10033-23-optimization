#!/usr/bin/env python3
"""换井续接联场景验收脚本：把任务叙事拆成可执行断言。

两种运行方式：
  1) 直接驱动领域服务（临时 SQLite，无需启动服务、无需第三方依赖）：
       cd backend && .venv/bin/python scripts/verify_well_continuation.py
  2) 对已启动的后端做 HTTP 全流程（会先调用 /reset）：
       cd backend && .venv/bin/python scripts/verify_well_continuation.py --http http://127.0.0.1:8000

退出码 0 表示全部不变量通过。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

PASS_COUNT = 0
FAIL_COUNT = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS_COUNT, FAIL_COUNT
    if condition:
        PASS_COUNT += 1
        print(f"  PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        FAIL_COUNT += 1
        print(f"  FAIL  {name}" + (f"  [{detail}]" if detail else ""))


CANONICAL_VOUCHER = {
    "voucher_no": "VC-20261128-R8-OLD01",
    "sample_no": "GW-S-2026-R8-01",
    "well_no": "MW-OLD-01",
    "round_sequence": 8,
    "round_kind": "例行",
    "sampling_time": "2026-11-28T08:30:00",
    "sampler": "郑海峰",
    "item": "总砷",
    "value": "0.12 mg/L",
    "standard": "0.01 mg/L",
    "conclusion": "超标",
    "exceed_no": "EXC-GW-2026-R8-01",
    "lab_report_no": "LAB-GW-20261205-AS08",
    "uploader": "郑海峰",
    "source": "第8轮迟到样现场凭证补录",
}

LINK_NO = "WCL-2026-R8R9-01"
ADD_NO = "ADD-GW-2026-R8X-01"
RECEIPT_NO = "RCP-GW-2026-R8-EXC01"
NOTICE_NO = "STOP-MW-OLD-01-20261205"
OLD_WELL = "MW-OLD-01"
NEW_WELL = "MW-NEW-01"


def assert_final_checks(scenario: dict, label: str) -> None:
    checks = scenario.get("checks", {})
    for key, item in checks.items():
        check(f"[{label}] 自检项 {key}", bool(item.get("pass")), item.get("detail", ""))


def run_direct() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="wc-verify-"))
    os.environ["WELL_CONTINUATION_DB"] = str(tmp / "well_continuation.sqlite3")
    os.environ["WORKBENCH_DB"] = str(tmp / "workbench.sqlite3")

    from app.services.well_continuation import continuation  # noqa: E402

    print("== 1. 初始种子场景 ==")
    s = continuation.scenario()
    check("同一地块与双井种子", s["case"]["plot_no"] == "PLOT-WC-01" and len(s["wells"]) == 2)
    link = s["links"][0]
    check("续接联编号与轮次", link["link_no"] == LINK_NO and link["old_round_sequence"] == 8 and link["new_round_sequence"] == 9)
    r9 = next(r for r in s["rounds"] if r["round_ref"] == link["new_round_ref"])
    check("新井第9轮例行已领用且绑定新井", r9["task_status"] == "已领用" and r9["well_no"] == NEW_WELL and bool(r9["requisition_no"]))
    add = s["add_tests"][0]
    check("加测请求已提交但任务待落库触发", add["add_no"] == ADD_NO and add["request_status"] == "已提交" and add["task_status"] == "待落库触发" and not add["claimable"])
    receipt = s["receipts"][0]
    check("原回执暂扣/暂停发送且保留原安排", receipt["status"] == "暂扣" and receipt["original_arrangement"]["plan_well_no"] == OLD_WELL)
    notice = s["stop_notices"][0]
    check("停采通知已批准未生效", notice["approval_status"] == "已批准" and notice["effective_status"] == "待确认")
    check("初始无落库样品/凭证", s["samples"] == [] and s["vouchers"] == [])

    print("== 2. 第8轮超标旧样凭证补传落库 ==")
    res = continuation.upload_voucher(CANONICAL_VOUCHER)
    check("补传成功", res["ok"], res.get("message", ""))
    check("首次补传 counted=True", res.get("counted") is True and res.get("duplicated") is False)
    s = continuation.scenario()
    sample = next(x for x in s["samples"] if x["sample_no"] == "GW-S-2026-R8-01")
    check("旧样固化物理井/第8轮/原采样时间",
          sample["well_no"] == OLD_WELL and sample["round_sequence"] == 8 and sample["sampling_time"] == "2026-11-28T08:30:00")
    check("落库后仅一条凭证", len(s["vouchers"]) == 1)
    add = next(a for a in s["add_tests"] if a["add_no"] == ADD_NO)
    check("超标触发唯一可领取加测任务", add["task_status"] == "可领取" and add["claimable"] is True and len(s["add_tests"]) == 1)
    receipt = next(r for r in s["receipts"] if r["receipt_no"] == RECEIPT_NO)
    check("落库不自动补发回执（仍暂扣）", receipt["status"] == "暂扣")
    check("超标号标记落库", next(e for e in s["exceedances"] if e["exceed_no"] == "EXC-GW-2026-R8-01")["sample_landed"] is True)

    print("== 3. 同一凭证重复补传幂等 ==")
    dup = continuation.upload_voucher(dict(CANONICAL_VOUCHER))
    check("重复补传返回 duplicated", dup["ok"] and dup.get("duplicated") is True and dup.get("counted") is False, dup.get("message", ""))
    s = continuation.scenario()
    check("重复补传不新增样品/凭证/加测单",
          len(s["samples"]) == 1 and len(s["vouchers"]) == 1 and len(s["add_tests"]) == 1)

    print("== 4. 同一时刻另一口井采样单独留档 ==")
    parallel = continuation.upload_voucher({
        "voucher_no": "VC-20261128-SAMETIME-NEW01", "sample_no": "GW-S-2026-R8-SAMETIME-02",
        "well_no": NEW_WELL, "round_sequence": 8, "round_kind": "同期比对",
        "sampling_time": "2026-11-28T08:30:00", "sampler": "林野", "item": "氨氮",
        "value": "0.18 mg/L", "standard": "0.50 mg/L", "conclusion": "达标", "uploader": "林野",
    })
    check("他井同刻凭证归档成功", parallel["ok"], parallel.get("message", ""))
    s = continuation.scenario()
    check("两份样品分属不同物理井且时刻相同",
          len(s["samples"]) == 2
          and {x["well_no"] for x in s["samples"]} == {OLD_WELL, NEW_WELL}
          and all(x["sampling_time"] == "2026-11-28T08:30:00" for x in s["samples"]))
    check("达标他井样不触发加测单", len(s["add_tests"]) == 1)

    print("== 5. 核销前置门槛 ==")
    premature = continuation.claim_add(ADD_NO, confirm_stop=True)
    check("未核销续接联禁止领取", (not premature["ok"]) and premature["code"] == "LINK_WRITE_OFF_REQUIRED", premature.get("code", ""))

    print("== 6. 核销换井续接联 ==")
    wo = continuation.write_off_link(LINK_NO, operator="监测井管理科")
    check("核销成功", wo["ok"], wo.get("message", ""))
    s = continuation.scenario()
    link = s["links"][0]
    r8_sample = next(x for x in s["samples"] if x["sample_no"] == "GW-S-2026-R8-01")
    check("续接联状态已核销并记录核销人", link["status"] == "已核销" and link["write_off_by"] == "监测井管理科")
    check("第8轮已取旧样同步核销且身份不变", r8_sample["write_off_status"] == "已核销" and r8_sample["well_no"] == OLD_WELL)
    wo2 = continuation.write_off_link(LINK_NO)
    check("重复核销幂等", wo2["ok"] and wo2.get("duplicated") is True)

    print("== 7. 外业领取唯一加测 + 同时确认停采 ==")
    claim = continuation.claim_add(ADD_NO, claimer="林野（外业一组）", confirm_stop=True)
    check("领取成功", claim["ok"], claim.get("message", ""))
    check("领取同时确认停采", bool((claim.get("add_test") or {}).get("claim", {}).get("stop_confirmed_together")))
    s = continuation.scenario()
    notice = next(n for n in s["stop_notices"] if n["notice_no"] == NOTICE_NO)
    old_well = next(w for w in s["wells"] if w["well_no"] == OLD_WELL)
    add = next(a for a in s["add_tests"] if a["add_no"] == ADD_NO)
    check("停采通知已生效", notice["effective_status"] == "已生效" and bool(notice["effective_at"]))
    check("旧井档案状态=已停采", old_well["status"] == "已停采")
    check("加测承担井解析为续接新井", add["bearing_well_no"] == NEW_WELL, add.get("bearing_reason", ""))
    check("加测只领取一次（状态已领取）", add["task_status"] == "已领取" and add["claim"]["claimed_by"] == "林野（外业一组）")

    print("== 8. 重复领取被拒 ==")
    claim2 = continuation.claim_add(ADD_NO)
    check("第二次领取返回 ALREADY_CLAIMED", (not claim2["ok"]) and claim2["code"] == "ALREADY_CLAIMED", claim2.get("code", ""))

    print("== 9. 停采后派新样拦截 / 已取旧样可补 ==")
    blocked = continuation.upload_voucher({
        "voucher_no": "VC-AFTER-STOP-NEW", "sample_no": "GW-S-AFTER-STOP-1", "well_no": OLD_WELL,
        "round_sequence": 10, "sampling_time": "2026-12-07T09:00:00", "conclusion": "达标",
    })
    check("生效后旧井新样被拦截", (not blocked["ok"]) and blocked["code"] == "OLD_WELL_STOPPED", blocked.get("code", ""))
    old_backfill = continuation.upload_voucher({
        "voucher_no": "VC-20261120-R7-OLD01", "sample_no": "GW-S-2026-R7-02", "well_no": OLD_WELL,
        "round_sequence": 7, "sampling_time": "2026-11-20T09:00:00", "sampler": "郑海峰",
        "item": "pH", "value": "7.2", "standard": "6-9", "conclusion": "达标",
    })
    check("停采前已取旧样仍可补录留档", old_backfill["ok"], old_backfill.get("message", ""))

    print("== 10. 补发原回执（同号） ==")
    ri = continuation.reissue_receipt(RECEIPT_NO)
    check("补发成功", ri["ok"], ri.get("message", ""))
    receipt = ri["receipt"]
    check("回执号不变且状态已补发", receipt["receipt_no"] == RECEIPT_NO and receipt["status"] == "已补发" and receipt["delivery_status"] == "已发送")
    ri2 = continuation.reissue_receipt(RECEIPT_NO)
    check("重复补发幂等", ri2["ok"] and ri2.get("duplicated") is True)

    print("== 11. 同一加测号续办：资格核验 ==")
    elig_res = continuation.eligibility(ADD_NO)
    q = elig_res["qualification"]
    check("核验返回 ok", elig_res["ok"])
    check("当前可出发且资格井为新井", q["can_depart"] is True and q["resolved_bearing_well_no"] == NEW_WELL, q.get("summary", ""))
    check("原安排旧井不可按原计划出发", q["original_plan_departable"] is False)
    old_q = next(w for w in q["eligible_wells"] if w["well_no"] == OLD_WELL)
    new_q = next(w for w in q["eligible_wells"] if w["well_no"] == NEW_WELL)
    check("资格清单：旧井无资格/新井有资格", old_q["eligible"] is False and new_q["eligible"] is True)
    check("第8轮旧样轮次完整性保留",
          q["round_integrity"]["r8_well_no"] == OLD_WELL and q["round_integrity"]["r8_round"] == 8
          and q["round_integrity"]["r8_sampling_time"] == "2026-11-28T08:30:00")
    check("新井第9轮重复开单数=0", q["round_integrity"]["r9_duplicate_orders"] == 0)

    print("== 12. 登记出发落到新井 ==")
    dep = continuation.depart(ADD_NO)
    check("出发登记成功", dep["ok"], dep.get("message", ""))
    check("出发井=续接新井", dep["add_test"]["departure"]["departure_well_no"] == NEW_WELL and dep["add_test"]["departure"]["status"] == "已出发")

    print("== 13. 通用业务库镜像一致 ==")
    from app.store import store  # noqa: E402
    gw_rows = store.rows("groundwater_test")
    mirrored_r8 = next((r for r in gw_rows if r.get("样品编号") == "GW-S-2026-R8-01"), None)
    check("第8轮旧样已镜像到地下水检测模块且挂旧井/第8轮",
          mirrored_r8 is not None and mirrored_r8["关联监测井"] == OLD_WELL and mirrored_r8.get("轮次") == "第8轮" and mirrored_r8["判定结论"] == "超标")
    well_rows = store.rows("monitor_well")
    mirrored_old = next((w for w in well_rows if w.get("井位编号") == OLD_WELL), None)
    mirrored_r9 = next((w for w in well_rows if w.get("井位编号") == NEW_WELL), None)
    check("通用监测井模块旧井状态=已停采、新井在册", mirrored_old and mirrored_old["status"] == "已停采" and mirrored_r9 is not None and mirrored_r9["status"] == "运行中")
    r9_gw = next((r for r in gw_rows if r.get("领用单号") == "REQ-R9-MW-NEW-01-20261203"), None)
    check("通用地下水模块保留唯一第9轮已领新井任务", r9_gw is not None and r9_gw["关联监测井"] == NEW_WELL and r9_gw.get("任务状态") == "已领用")
    r9_count = sum(1 for r in gw_rows if r.get("轮次序号") == 9 and r.get("关联监测井") == NEW_WELL)
    check("新井第9轮记录只有一条（未重复开单）", r9_count == 1, f"count={r9_count}")

    print("== 14. 最终自检看板全部通过 ==")
    assert_final_checks(continuation.scenario(), "direct-final")

    print("== 15. 一键标准剧本（重置后完整闭环） ==")
    replay = continuation.replay_canonical_flow()
    check("标准剧本整体 ok", replay["ok"], replay.get("message", ""))
    for step in replay.get("steps", []):
        check(f"剧本步骤：{step['step'][:24]}", step["ok"], step.get("message", "")[:80])
    assert_final_checks(replay["scenario"], "replay")
    return 0 if FAIL_COUNT == 0 else 1


def http_request(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    url = base.rstrip("/") + path
    data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except Exception:
            return exc.code, {"ok": False, "message": str(exc)}


def run_http(base: str) -> int:
    print(f"== HTTP 全流程 against {base} ==")
    status, health = http_request(base, "GET", "/api/health")
    check("后端健康检查", status == 200 and health.get("ok") is True, str(health)[:120])

    status, _ = http_request(base, "POST", "/api/well-continuation/reset")
    check("场景重置", status == 200)

    # 别名前缀可读性
    for prefix in ("/api/well_continuation", "/api/well-switch"):
        st, data = http_request(base, "GET", f"{prefix}/scenario")
        check(f"别名前缀 {prefix}/scenario 可用", st == 200 and data.get("case", {}).get("plot_no") == "PLOT-WC-01")

    st, data = http_request(base, "POST", "/api/well-continuation/vouchers/upload", CANONICAL_VOUCHER)
    check("HTTP 补传落库", st == 200 and data.get("ok") is True, data.get("message", ""))
    st, dup = http_request(base, "POST", "/api/well-continuation/vouchers/upload", dict(CANONICAL_VOUCHER))
    check("HTTP 重复凭证幂等", dup.get("ok") is True and dup.get("duplicated") is True)
    st, par = http_request(base, "POST", "/api/well-continuation/vouchers/upload", {
        "voucher_no": "VC-20261128-SAMETIME-NEW01", "sample_no": "GW-S-2026-R8-SAMETIME-02",
        "well_no": NEW_WELL, "round_sequence": 8, "sampling_time": "2026-11-28T08:30:00",
        "conclusion": "达标"})
    check("HTTP 同刻他井单独留档", par.get("ok") is True)

    st, wo = http_request(base, "POST", f"/api/well-continuation/links/{LINK_NO}/write-off", {"operator": "验收脚本"})
    check("HTTP 核销续接联", wo.get("ok") is True, wo.get("message", ""))

    st, claim = http_request(base, "POST", f"/api/well-continuation/add-tests/{ADD_NO}/claim",
                             {"claimer": "验收外业员", "confirm_stop": True})
    check("HTTP 领取加测+确认停采", claim.get("ok") is True and claim.get("add_test", {}).get("bearing_well_no") == NEW_WELL,
          claim.get("message", ""))
    st, claim2 = http_request(base, "POST", f"/api/well-continuation/add-tests/{ADD_NO}/claim", {})
    check("HTTP 重复领取被拒", claim2.get("ok") is False and claim2.get("code") == "ALREADY_CLAIMED")

    st, ri = http_request(base, "POST", f"/api/well-continuation/receipts/{RECEIPT_NO}/reissue", {})
    check("HTTP 补发同号回执", ri.get("ok") is True and ri.get("receipt", {}).get("receipt_no") == RECEIPT_NO)

    st, qd = http_request(base, "GET", f"/api/well-continuation/add-tests/{ADD_NO}/eligibility")
    q = qd.get("qualification", {})
    check("HTTP 资格核验：新井有资格可出发", q.get("can_depart") is True and q.get("resolved_bearing_well_no") == NEW_WELL, q.get("summary", ""))

    st, dep = http_request(base, "POST", f"/api/well-continuation/add-tests/{ADD_NO}/depart", {})
    check("HTTP 登记出发到新井", dep.get("ok") is True and dep.get("add_test", {}).get("departure", {}).get("departure_well_no") == NEW_WELL)

    st, sc = http_request(base, "GET", "/api/well-continuation/scenario")
    failed = [k for k, v in sc.get("checks", {}).items() if not v.get("pass")]
    check("HTTP 最终自检全部通过", not failed, f"未通过={failed}")

    # 统一中文动作入口 + 一键演练
    st, act = http_request(base, "POST", "/api/well-continuation/action", {"action": "重置场景"})
    check("统一动作入口-重置", act.get("ok") is True)
    st, replay = http_request(base, "POST", "/api/well-continuation/action", {"action": "标准演练"})
    check("统一动作入口-标准演练", replay.get("ok") is True and all(s.get("ok") for s in replay.get("steps", [])))
    st, unknown = http_request(base, "POST", "/api/well-continuation/action", {"action": "不存在的动作"})
    check("未知动作被拒", unknown.get("ok") is False and unknown.get("code") == "UNKNOWN_ACTION")
    return 0 if FAIL_COUNT == 0 else 1


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--http":
        return run_http(sys.argv[2])
    return run_direct()


if __name__ == "__main__":
    raise SystemExit(main())
