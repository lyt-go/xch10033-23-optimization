"""换井续接联专项 HTTP 路由。

路由以相对路径声明，由 app.main 用 build_well_continuation_router() 为每组前缀
构建独立路由实例并挂载：
  /api/well-continuation   （连字符主前缀，与 /api/cross-link 风格一致）
  /api/well_continuation   （下划线模块键风格，与 /api/monitor_well 一致）
  /api/well-switch、/api/well-relay （语义别名）
业务规则全部在 app.services.well_continuation 中，路由不做判断。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException

from app.services.well_continuation import continuation


def _body(payload: dict[str, Any] | None) -> dict[str, Any]:
    return payload if isinstance(payload, dict) else {}


# ---------------- 端点函数（不绑定具体前缀，便于工厂重复挂载） ----------------

def index() -> dict[str, Any]:
    return {
        "module": "well_continuation",
        "name": "换井续接联",
        "description": "停旧井与启新井时续接井次测序，关联实际测井档案与监测轮次的换井续接联工作流",
        "primary_prefix": "/api/well-continuation",
        "aliases": ["/api/well_continuation", "/api/well-switch", "/api/well-relay"],
        "endpoints": [
            "GET  /scenario",
            "GET  /links", "GET  /links/{link_no}",
            "GET  /wells", "GET  /wells/{well_no}",
            "GET  /rounds", "GET  /samples", "GET  /vouchers",
            "GET  /exceedances", "GET  /receipts/{receipt_no}",
            "GET  /stop-notices", "GET  /stop-notices/{notice_no}",
            "GET  /add-tests", "GET  /add-tests/{add_no}", "GET  /add-tests/{add_no}/eligibility",
            "GET  /events",
            "POST /vouchers/upload", "POST /samples/backfill",
            "POST /links/{link_no}/write-off", "POST /samples/{sample_no}/write-off",
            "POST /stop-notices/{notice_no}/confirm",
            "POST /add-tests/{add_no}/claim", "POST /add-tests/{add_no}/eligibility",
            "POST /add-tests/{add_no}/depart",
            "POST /receipts/{receipt_no}/reissue",
            "POST /exceedances/{exceed_no}/ensure-add-task",
            "POST /action", "POST /scenario/replay", "POST /reset",
        ],
    }


def get_scenario() -> dict[str, Any]:
    """返回完整场景快照与全部验收不变量检查结果（前端看板与验收脚本的主入口）。"""
    return continuation.scenario()


def reset_scenario() -> dict[str, Any]:
    return continuation.reset()


def replay_scenario() -> dict[str, Any]:
    """重置并按叙事规定顺序一键走通标准闭环（逐步返回结果）。"""
    return continuation.replay_canonical_flow()


def list_links() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["links"], "total": len(snap["links"])}


def get_link(link_no: str) -> dict[str, Any]:
    detail = continuation.link_detail(link_no)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"换井续接联 {link_no} 不存在")
    return detail


def list_wells() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["wells"], "total": len(snap["wells"])}


def get_well(well_no: str) -> dict[str, Any]:
    snap = continuation.scenario()
    well = next((w for w in snap["wells"] if w["well_no"] == well_no), None)
    if well is None:
        raise HTTPException(status_code=404, detail=f"监测井 {well_no} 不存在")
    rounds = [r for r in snap["rounds"] if r["well_no"] == well_no]
    prior = [r for r in snap.get("prior_rounds", []) if r["well_no"] == well_no]
    return {"well": well, "rounds": rounds, "prior_rounds": prior,
            "samples": [s for s in snap["samples"] if s["well_no"] == well_no]}


def list_rounds() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": [*snap["prior_rounds"], *snap["rounds"]],
            "operational": snap["rounds"], "total": len(snap["prior_rounds"]) + len(snap["rounds"])}


def list_samples() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["samples"], "total": len(snap["samples"])}


def list_vouchers() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["vouchers"], "total": len(snap["vouchers"])}


def list_exceedances() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["exceedances"], "total": len(snap["exceedances"])}


def list_receipts() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["receipts"], "total": len(snap["receipts"])}


def get_receipt(receipt_no: str) -> dict[str, Any]:
    detail = continuation.receipt_detail(receipt_no)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"回执 {receipt_no} 不存在")
    return detail


def list_stop_notices() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["stop_notices"], "total": len(snap["stop_notices"])}


def get_stop_notice(notice_no: str) -> dict[str, Any]:
    snap = continuation.scenario()
    notice = next((n for n in snap["stop_notices"] if n["notice_no"] == notice_no), None)
    if notice is None:
        raise HTTPException(status_code=404, detail=f"停采通知 {notice_no} 不存在")
    return {"stop_notice": notice}


def list_add_tests() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": snap["add_tests"], "total": len(snap["add_tests"])}


def get_add_test(add_no: str) -> dict[str, Any]:
    detail = continuation.add_detail(add_no)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"加测号 {add_no} 不存在")
    return detail


def get_eligibility(add_no: str) -> dict[str, Any]:
    result = continuation.eligibility(add_no, persist=False)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message"))
    return result


def list_events() -> dict[str, Any]:
    snap = continuation.scenario()
    return {"items": list(reversed(snap["events"])), "total": len(snap["events"])}


def upload_voucher(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return continuation.upload_voucher(_body(payload))


def backfill_sample(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return continuation.backfill_sample(_body(payload))


def write_off_link(link_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    body = _body(payload)
    return continuation.write_off_link(
        link_no,
        operator=body.get("operator", "监测井管理科"),
        remark=body.get("remark", body.get("write_off_remark", "")),
    )


def write_off_sample(sample_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return continuation.write_off_sample(sample_no, operator=_body(payload).get("operator", "监测井管理科"))


def confirm_stop(notice_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    body = _body(payload)
    return continuation.confirm_stop(
        notice_no,
        operator=body.get("operator", "林野（外业一组）"),
        source=body.get("source", "监测井管理页"),
    )


def claim_add(add_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    body = _body(payload)
    confirm_stop = body.get("confirm_stop", True)
    if isinstance(confirm_stop, str):
        confirm_stop = confirm_stop.lower() not in ("false", "0", "否", "不确认")
    return continuation.claim_add(
        add_no,
        claimer=body.get("claimer", body.get("operator", "林野（外业一组）")),
        confirm_stop=bool(confirm_stop),
    )


def check_eligibility(add_no: str) -> dict[str, Any]:
    return continuation.eligibility(add_no, persist=True)


def depart_add(add_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return continuation.depart(add_no, operator=_body(payload).get("operator", "林野（外业一组）"))


def reissue_receipt(receipt_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return continuation.reissue_receipt(receipt_no, operator=_body(payload).get("operator", "检测上传对接人"))


def ensure_add_task(exceed_no: str) -> dict[str, Any]:
    return continuation.ensure_add_task(exceed_no)


def unified_action(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    body = _body(payload)
    action = str(body.get("action", "")).strip()
    params = {k: v for k, v in body.items() if k != "action"}
    action_map = {
        "补传凭证": lambda: continuation.upload_voucher(params),
        "上传凭证": lambda: continuation.upload_voucher(params),
        "凭证补录": lambda: continuation.upload_voucher(params),
        "补录旧样": lambda: continuation.backfill_sample(params),
        "样品补录": lambda: continuation.backfill_sample(params),
        "核销续接联": lambda: continuation.write_off_link(
            params.get("link_no", ""), params.get("operator", "监测井管理科"), params.get("remark", "")),
        "核销旧样": lambda: continuation.write_off_sample(params.get("sample_no", ""), params.get("operator", "监测井管理科")),
        "确认停采": lambda: continuation.confirm_stop(
            params.get("notice_no", ""), params.get("operator", "林野（外业一组）"), params.get("source", "统一动作入口")),
        "领取加测": lambda: continuation.claim_add(
            params.get("add_no", ""), params.get("claimer", "林野（外业一组）"), bool(params.get("confirm_stop", True))),
        "领取任务": lambda: continuation.claim_add(
            params.get("add_no", ""), params.get("claimer", "林野（外业一组）"), bool(params.get("confirm_stop", True))),
        "补发回执": lambda: continuation.reissue_receipt(params.get("receipt_no", ""), params.get("operator", "检测上传对接人")),
        "资格核验": lambda: continuation.eligibility(params.get("add_no", ""), persist=True),
        "出发": lambda: continuation.depart(params.get("add_no", ""), params.get("operator", "林野（外业一组）")),
        "登记出发": lambda: continuation.depart(params.get("add_no", ""), params.get("operator", "林野（外业一组）")),
        "确保加测任务": lambda: continuation.ensure_add_task(params.get("exceed_no", "")),
        "标准演练": lambda: continuation.replay_canonical_flow(),
        "重置场景": lambda: continuation.reset(),
    }
    handler = action_map.get(action)
    if handler is None:
        return {"ok": False, "code": "UNKNOWN_ACTION",
                "message": f"动作「{action}」不属于换井续接联可执行范围",
                "supported": list(action_map)}
    return handler()


def register_routes(router: APIRouter) -> None:
    """把全部端点注册到给定路由实例（路径均为相对路径，前缀由 include 时指定）。"""
    router.get("")(index)
    router.get("/scenario")(get_scenario)
    router.post("/reset")(reset_scenario)
    router.post("/scenario/replay")(replay_scenario)

    router.get("/links")(list_links)
    router.get("/links/{link_no}")(get_link)

    router.get("/wells")(list_wells)
    router.get("/wells/{well_no}")(get_well)

    router.get("/rounds")(list_rounds)
    router.get("/samples")(list_samples)
    router.get("/vouchers")(list_vouchers)
    router.get("/exceedances")(list_exceedances)

    router.get("/receipts")(list_receipts)
    router.get("/receipts/{receipt_no}")(get_receipt)

    router.get("/stop-notices")(list_stop_notices)
    router.get("/stop-notices/{notice_no}")(get_stop_notice)

    router.get("/add-tests")(list_add_tests)
    router.get("/add-tests/{add_no}")(get_add_test)
    router.get("/add-tests/{add_no}/eligibility")(get_eligibility)
    router.post("/add-tests/{add_no}/eligibility")(check_eligibility)
    router.post("/add-tests/{add_no}/claim")(claim_add)
    router.post("/add-tests/{add_no}/depart")(depart_add)

    router.get("/events")(list_events)

    router.post("/vouchers/upload")(upload_voucher)
    router.post("/samples/backfill")(backfill_sample)
    router.post("/links/{link_no}/write-off")(write_off_link)
    router.post("/samples/{sample_no}/write-off")(write_off_sample)
    router.post("/stop-notices/{notice_no}/confirm")(confirm_stop)
    router.post("/receipts/{receipt_no}/reissue")(reissue_receipt)
    router.post("/exceedances/{exceed_no}/ensure-add-task")(ensure_add_task)
    router.post("/action")(unified_action)


def build_well_continuation_router() -> APIRouter:
    """构建一个全新的路由实例，供不同前缀分别挂载，避免共享路由导致 OpenAPI operationId 重复。"""
    router = APIRouter(tags=["换井续接联"])
    register_routes(router)
    return router


# 保留一个默认实例（便于直接 import 使用；main 实际通过工厂按多前缀挂载）。
router = build_well_continuation_router()
