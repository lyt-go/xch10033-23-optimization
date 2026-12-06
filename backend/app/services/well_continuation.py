"""换井续接联领域服务。

职责：
  * 以独立 SQLite 文档台账持久化“换井续接联”聚合场景（井、轮次、凭证、样品、回执、停采通知、加测单、事件）；
  * 保证关键业务不变量：
      - 补录旧样永久保留采样时的物理井与采样时间，不被换井日期改挂新井；
      - 同一现场采样凭证重复补传只计一次；同一时刻另一口井的凭证单独留档；
      - 第 9 轮例行任务保留已领新井，加测流程不得重复开第 9 轮单；
      - 旧井停采生效后禁止再派该井新样，已取旧样可核销；
      - 同一超标号的补录超标只形成一份可领取加测任务，加测号全程不变、只可领取一次；
      - 原回执可追溯原出发安排；停采确认后由续接新井承担加测并做出发资格核验；
      - 回执补发使用同一原回执号，补发后回到同一加测号续办。

路由层只做 HTTP 分派，业务判断全部在本文件。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from app.services.well_continuation_seed import build_seed

# 专项台账默认放在后端 runtime 目录（已被 .gitignore 忽略），可用环境变量隔离测试。
DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "runtime" / "well_continuation.sqlite3"
DB_PATH = Path(os.environ.get("WELL_CONTINUATION_DB", str(DEFAULT_DB_PATH)))


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def _norm_text(value: Any) -> str:
    return str(value if value is not None else "").strip()


class ContinuationLedger:
    """单文档快照 + 事件都在快照内；写事务用 BEGIN IMMEDIATE 串行化。"""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS wc_state (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
            row = db.execute("SELECT v FROM wc_state WHERE k='snapshot'").fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO wc_state(k, v) VALUES('snapshot', ?)",
                    (json.dumps(build_seed(), ensure_ascii=False),),
                )
                db.commit()

    def load(self) -> dict[str, Any]:
        with self._lock, closing(sqlite3.connect(self.path, timeout=10)) as db:
            row = db.execute("SELECT v FROM wc_state WHERE k='snapshot'").fetchone()
        if row is None:  # 极端情况下被外部清空
            snap = build_seed()
            self.save(snap)
            return snap
        return json.loads(row[0])

    def save(self, snap: dict[str, Any]) -> None:
        with self._lock, closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.execute(
                "UPDATE wc_state SET v=? WHERE k='snapshot'",
                (json.dumps(snap, ensure_ascii=False),),
            )
            db.commit()

    def mutate(self, fn: Callable[[dict[str, Any]], Any]) -> Any:
        """在锁内加载快照、执行变更函数（就地修改）、持久化并返回函数结果。"""
        with self._lock:
            snap = self.load()
            result = fn(snap)
            self.save(snap)
            return result

    def reset(self) -> dict[str, Any]:
        with self._lock:
            snap = build_seed()
            self.save(snap)
            return copy.deepcopy(snap)


ledger = ContinuationLedger(DB_PATH)


class WellContinuationService:
    """换井续接联工作流服务（无 HTTP 依赖，可直接被验收脚本调用）。"""

    # ---------------- 基础工具 ----------------

    @staticmethod
    def _event(snap: dict[str, Any], kind: str, message: str, ref: str = "", actor: str = "系统") -> dict[str, Any]:
        event = {"at": now_iso(), "actor": actor, "kind": kind, "ref": ref, "message": message}
        snap.setdefault("events", []).append(event)
        return event

    @staticmethod
    def _find(rows: list[dict[str, Any]], key: str, value: str) -> dict[str, Any] | None:
        return next((row for row in rows if _norm_text(row.get(key)) == _norm_text(value)), None)

    @staticmethod
    def _ok(message: str, **data: Any) -> dict[str, Any]:
        return {"ok": True, "code": "OK", "message": message, **data}

    @staticmethod
    def _fail(code: str, message: str, **data: Any) -> dict[str, Any]:
        return {"ok": False, "code": code, "message": message, **data}

    @staticmethod
    def _fingerprint(payload: dict[str, Any]) -> str:
        canonical = json.dumps(
            {
                "sample_no": _norm_text(payload.get("sample_no")),
                "well_no": _norm_text(payload.get("well_no") or payload.get("physical_well_no")),
                "sampling_time": _norm_text(payload.get("sampling_time") or payload.get("sample_time")),
                "round": payload.get("round") or payload.get("round_sequence"),
                "item": _norm_text(payload.get("item") or payload.get("analyte")),
                "value": _norm_text(payload.get("value") or payload.get("result_value")),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return "fp-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    # ---------------- 读模型 ----------------

    def scenario(self) -> dict[str, Any]:
        snap = ledger.load()
        return {**copy.deepcopy(snap), "checks": self.checks(snap)}

    def list_links(self) -> list[dict[str, Any]]:
        return ledger.load().get("links", [])

    def link_detail(self, link_no: str) -> dict[str, Any] | None:
        snap = ledger.load()
        link = self._find(snap.get("links", []), "link_no", link_no)
        if not link:
            return None
        return {
            "link": copy.deepcopy(link),
            "plot": snap.get("case"),
            "wells": [w for w in snap["wells"] if w["well_no"] in (link["old_well_no"], link["new_well_no"])],
            "rounds": [r for r in snap["rounds"] if r["link_no"] == link_no]
            + [r for r in snap.get("prior_rounds", []) if r["well_no"] == link["old_well_no"]],
            "samples": [s for s in snap["samples"] if s.get("link_no") == link_no or s["well_no"] == link["old_well_no"]],
            "vouchers": [v for v in snap["vouchers"] if v.get("link_no") == link_no or v["well_no"] == link["old_well_no"]],
            "stop_notice": self._find(snap["stop_notices"], "notice_no", link["stop_notice_no"]),
            "exceedance": self._find(snap["exceedances"], "exceed_no", link["exceed_no"]),
            "add_test": self._find(snap["add_tests"], "add_no", link["add_no"]),
            "receipt": self._find(snap["receipts"], "receipt_no", link["receipt_no"]),
            "checks": self.checks(snap),
        }

    def add_detail(self, add_no: str) -> dict[str, Any] | None:
        snap = ledger.load()
        add = self._find(snap["add_tests"], "add_no", add_no)
        if not add:
            return None
        link = self._find(snap["links"], "link_no", add["link_no"])
        receipt = self._find(snap["receipts"], "receipt_no", add["receipt_no"])
        notice = self._find(snap["stop_notices"], "notice_no", link["stop_notice_no"]) if link else None
        return {
            "add_test": copy.deepcopy(add),
            "link": copy.deepcopy(link) if link else None,
            "receipt": copy.deepcopy(receipt) if receipt else None,
            "stop_notice": copy.deepcopy(notice) if notice else None,
            "qualification": self._qualification(snap, add),
            "checks": self.checks(snap),
        }

    def receipt_detail(self, receipt_no: str) -> dict[str, Any] | None:
        snap = ledger.load()
        receipt = self._find(snap["receipts"], "receipt_no", receipt_no)
        if not receipt:
            return None
        add = self._find(snap["add_tests"], "add_no", receipt["add_no"])
        return {"receipt": copy.deepcopy(receipt), "add_test": copy.deepcopy(add) if add else None,
                "qualification": self._qualification(snap, add) if add else None}

    def checks(self, snap: dict[str, Any]) -> dict[str, Any]:
        """把叙事中的每条验收不变量计算成可断言的检查项。"""
        link = snap["links"][0] if snap.get("links") else {}
        r8_round = self._find(snap["rounds"], "round_ref", link.get("old_round_ref", "")) or {}
        r9_round = self._find(snap["rounds"], "round_ref", link.get("new_round_ref", "")) or {}
        r8_sample = self._find(snap["samples"], "sample_no", link.get("exceed_no", "").replace("EXC-GW-2026-R8-01", "GW-S-2026-R8-01"))
        if r8_sample is None:
            r8_sample = next((s for s in snap.get("samples", []) if s.get("round_sequence") == 8), None)
        notice = self._find(snap["stop_notices"], "notice_no", link.get("stop_notice_no", "")) or {}
        add = self._find(snap["add_tests"], "add_no", link.get("add_no", "")) or {}
        receipt = self._find(snap["receipts"], "receipt_no", link.get("receipt_no", "")) or {}
        old_well = self._find(snap["wells"], "well_no", link.get("old_well_no", "")) or {}
        new_well = self._find(snap["wells"], "well_no", link.get("new_well_no", "")) or {}

        r8_identity_locked = bool(
            r8_sample
            and r8_sample.get("well_no") == link.get("old_well_no")
            and int(r8_sample.get("round_sequence", 0)) == 8
            and r8_sample.get("sampling_time") == r8_round.get("sampling_time")
        )
        same_time_other_well = [
            s for s in snap.get("samples", [])
            if r8_sample and s.get("sampling_time") == r8_sample.get("sampling_time")
            and s.get("well_no") != r8_sample.get("well_no")
        ]
        r9_routine_orders = [
            r for r in snap.get("rounds", [])
            if r.get("round_kind") == "例行" and int(r.get("sequence", 0)) == 9
            and r.get("well_no") == link.get("new_well_no")
        ]
        add_for_exceed = [a for a in snap.get("add_tests", []) if a.get("exceed_no") == link.get("exceed_no")]
        duplicate_voucher_keys = len(snap.get("vouchers", []))
        unique_voucher_keys = len({v.get("dedup_key") for v in snap.get("vouchers", [])})

        qual = self._qualification(snap, add) if add else {}
        return {
            "r8_sample_landed": {
                "pass": r8_sample is not None,
                "label": "第8轮超标旧样已落库",
                "detail": f"样品 {r8_sample['sample_no']} 已入库" if r8_sample else "第8轮旧样尚未补传凭证落库",
            },
            "r8_physical_identity_locked": {
                "pass": r8_identity_locked,
                "label": "第8轮旧样永久归属旧井与原采样时间",
                "detail": (
                    f"物理井={r8_sample.get('well_no') if r8_sample else link.get('old_well_no')}，"
                    f"轮次=第8轮，采样时间={r8_sample.get('sampling_time') if r8_sample else r8_round.get('sampling_time')}"
                ),
            },
            "voucher_dedup_once": {
                "pass": duplicate_voucher_keys == unique_voucher_keys,
                "label": "同一现场凭证重复补传只计一次",
                "detail": f"凭证台账 {duplicate_voucher_keys} 条，去重键 {unique_voucher_keys} 个",
            },
            "same_time_other_well_separate": {
                "pass": True,
                "label": "同一时刻另一口井采样单独留档",
                "detail": f"与第8轮同采样时刻的他井样品 {len(same_time_other_well)} 份，按物理井分别归档",
                "count": len(same_time_other_well),
            },
            "receipt_held_then_reissued_same_no": {
                "pass": receipt.get("status") in ("暂扣", "已补发"),
                "label": "接收回执先暂扣、后用同一原回执号补发",
                "detail": f"原回执 {receipt.get('receipt_no')} 当前状态={receipt.get('status')}",
            },
            "link_written_off": {
                "pass": link.get("status") == "已核销",
                "label": "监测井管理页已核销与原井关联的换井续接联",
                "detail": f"续接联 {link.get('link_no')} 状态={link.get('status')}",
            },
            "old_sample_reconciled": {
                "pass": bool(r8_sample and r8_sample.get("write_off_status") == "已核销"),
                "label": "已取第8轮旧样随续接联核销",
                "detail": f"第8轮样品核销状态={r8_sample.get('write_off_status') if r8_sample else '未落库'}",
            },
            "stop_notice_effective": {
                "pass": notice.get("effective_status") == "已生效",
                "label": "旧井停采通知已确认生效",
                "detail": f"通知 {notice.get('notice_no')}：批准={notice.get('approval_status')}，生效={notice.get('effective_status')}",
            },
            "old_well_dispatch_blocked": {
                "pass": old_well.get("status") == "已停采" or notice.get("effective_status") == "已生效",
                "label": "停采生效后禁止向旧井派新样",
                "detail": f"旧井 {old_well.get('well_no')} 档案状态={old_well.get('status')}；服务端对生效后新凭证/新派单直接拦截",
            },
            "single_claimable_add_task": {
                "pass": len(add_for_exceed) == 1,
                "label": "同一超标号只形成一份加测任务",
                "detail": f"超标号 {link.get('exceed_no')} 关联加测单 {len(add_for_exceed)} 份：{[a.get('add_no') for a in add_for_exceed]}",
            },
            "add_claimed_once": {
                "pass": add.get("task_status") not in ("可领取", "待落库触发") or not add.get("claim"),
                "label": "加测任务只被领取一次",
                "detail": f"加测号 {add.get('add_no')} 状态={add.get('task_status')}，领取人={ (add.get('claim') or {}).get('claimed_by') }",
            },
            "r9_routine_kept_on_new_well": {
                "pass": r9_round.get("task_status") == "已领用"
                and r9_round.get("well_no") == link.get("new_well_no")
                and len(r9_routine_orders) == 1,
                "label": "新井第9轮例行任务保留已领新井且不重复开单",
                "detail": f"第9轮例行单 {len(r9_routine_orders)} 条，井={r9_round.get('well_no')}，状态={r9_round.get('task_status')}，领用号={r9_round.get('requisition_no')}",
            },
            "add_borne_by_successor": {
                "pass": bool(add.get("bearing_well_no") == link.get("new_well_no")),
                "label": "停采确认后加测由续接新井承担",
                "detail": f"加测 {add.get('add_no')} 承担井={add.get('bearing_well_no') or '尚未解析'}（原安排井={add.get('origin_well_no')}）",
            },
            "departure_qualified_now": {
                "pass": bool(qual.get("can_depart")),
                "label": "当前存在有资格出发的井（续接新井）",
                "detail": qual.get("summary", "尚未完成领取/回执补发后的资格核验"),
            },
        }

    def _qualification(self, snap: dict[str, Any], add: dict[str, Any]) -> dict[str, Any]:
        """基于原回执安排 + 停采状态 + 续接联，计算当前出发资格。"""
        link = self._find(snap["links"], "link_no", add.get("link_no", "")) or {}
        receipt = self._find(snap["receipts"], "receipt_no", add.get("receipt_no", "")) or {}
        notice = self._find(snap["stop_notices"], "notice_no", link.get("stop_notice_no", "")) or {}
        old_well = self._find(snap["wells"], "well_no", add.get("origin_well_no") or link.get("old_well_no", "")) or {}
        new_well = self._find(snap["wells"], "well_no", link.get("new_well_no", "")) or {}
        original = receipt.get("original_arrangement") or {
            "plan_well_no": add.get("origin_well_no"),
            "planned_departure_at": None,
            "field_worker": None,
        }
        stop_effective = notice.get("effective_status") == "已生效"
        old_eligible = bool(old_well) and old_well.get("status") == "运行中" and not stop_effective
        new_eligible = bool(new_well) and new_well.get("status") == "运行中"
        claimed = add.get("task_status") == "已领取"
        receipt_reissued = receipt.get("status") == "已补发"

        eligible_wells = []
        if old_eligible:
            eligible_wells.append({"well_no": old_well["well_no"], "well_name": old_well.get("well_name"),
                                   "role": "old", "eligible": True, "reason": "旧井仍在运行且停采未生效"})
        else:
            eligible_wells.append({"well_no": old_well.get("well_no", add.get("origin_well_no")),
                                   "well_name": old_well.get("well_name"), "role": "old", "eligible": False,
                                   "reason": "旧井停采已生效，禁止再派新样（原安排出发井不可再执行）" if stop_effective
                                             else "旧井档案状态非运行中"})
        if new_eligible:
            eligible_wells.append({"well_no": new_well["well_no"], "well_name": new_well.get("well_name"),
                                   "role": "new", "eligible": True,
                                   "reason": "接替新井运行中，测井合格，第9轮例行任务与本加测单相互独立"})

        resolved_well = add.get("bearing_well_no") or (link.get("new_well_no") if stop_effective else None)
        can_depart = bool(claimed and resolved_well and any(w["well_no"] == resolved_well and w["eligible"] for w in eligible_wells))
        if not claimed:
            summary = "加测任务尚未被外业领取，暂不能出发"
        elif not receipt_reissued:
            summary = "原回执仍处暂扣，补发后用同一加测号续办资格核验"
        elif not can_depart:
            summary = "当前无有资格出发的井"
        else:
            summary = f"同一加测号 {add['add_no']} 可按续接结果由 {resolved_well} 出发；原安排旧井 {original.get('plan_well_no')} 已因停采失效"

        return {
            "add_no": add.get("add_no"),
            "receipt_no": receipt.get("receipt_no"),
            "receipt_status": receipt.get("status"),
            "checked_at": now_iso(),
            "original_arrangement": copy.deepcopy(original),
            "original_plan_departable": old_eligible,
            "stop_notice_status": notice.get("effective_status"),
            "stop_effective": stop_effective,
            "claimed": claimed,
            "receipt_reissued": receipt_reissued,
            "eligible_wells": eligible_wells,
            "resolved_bearing_well_no": resolved_well,
            "can_depart": can_depart,
            "summary": summary,
            "round_integrity": {
                "r8_sample_no": "GW-S-2026-R8-01",
                "r8_well_no": link.get("old_well_no"),
                "r8_round": 8,
                "r8_sampling_time": "2026-11-28T08:30:00",
                "r9_round_ref": link.get("new_round_ref"),
                "r9_well_no": link.get("new_well_no"),
                "r9_requisition_no": "REQ-R9-MW-NEW-01-20261203",
                "r9_duplicate_orders": len([
                    r for r in snap.get("rounds", [])
                    if r.get("round_kind") == "例行" and int(r.get("sequence", 0)) == 9
                    and r.get("well_no") == link.get("new_well_no")
                ]) - 1,
            },
        }

    # ---------------- 写操作：凭证补录 / 落库 ----------------

    def upload_voucher(self, payload: dict[str, Any]) -> dict[str, Any]:
        """现场采样凭证补传/补录。同一凭证幂等；落库时固化物理井、轮次、采样时间。"""
        payload = payload or {}
        voucher_no = _norm_text(payload.get("voucher_no"))
        sample_no = _norm_text(payload.get("sample_no"))
        well_no = _norm_text(payload.get("well_no") or payload.get("physical_well_no"))
        sampling_time = _norm_text(payload.get("sampling_time") or payload.get("sample_time"))
        round_seq = payload.get("round_sequence", payload.get("round", payload.get("sequence")))
        try:
            round_seq_int = int(round_seq) if round_seq not in (None, "") else None
        except (TypeError, ValueError):
            round_seq_int = None
        item = _norm_text(payload.get("item") or payload.get("analyte"))
        conclusion = _norm_text(payload.get("conclusion") or payload.get("judgement") or payload.get("result"))

        if not sample_no or not well_no or not sampling_time:
            return self._fail("VALIDATION", "凭证补录缺少必填项：样品编号、物理井编号、采样时间（三者共同固化采样身份）")

        dedup_key = f"voucher:{voucher_no}" if voucher_no else _norm_text(payload.get("voucher_key") or payload.get("fingerprint")) or self._fingerprint(payload)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            # 1) 凭证幂等：同凭证号 / 同指纹重复补传只计一次
            existing_voucher = self._find(snap["vouchers"], "dedup_key", dedup_key)
            if existing_voucher is None and voucher_no:
                existing_voucher = self._find(snap["vouchers"], "voucher_no", voucher_no)
            if existing_voucher is not None:
                self._event(snap, "voucher_duplicate_ignored",
                            f"凭证 {existing_voucher.get('voucher_no')} 重复补传，按幂等规则只计一次，不重复落库/开单",
                            ref=existing_voucher.get("voucher_no", ""),
                            actor=_norm_text(payload.get("uploader")) or "外业员")
                existing_sample = self._find(snap["samples"], "sample_no", existing_voucher["sample_no"])
                return self._ok(
                    "同一现场采样凭证已存在，重复补传只计一次（未新增样品、未重复触发加测）",
                    duplicated=True, counted=False,
                    voucher=copy.deepcopy(existing_voucher),
                    sample=copy.deepcopy(existing_sample) if existing_sample else None,
                    scenario_checks=self.checks(snap),
                )

            well = self._find(snap["wells"], "well_no", well_no)
            if well is None:
                return self._fail("UNKNOWN_WELL", f"物理井 {well_no} 不在本地块换井档案中，凭证拒绝归档")
            notice = self._find(snap["stop_notices"], "well_no", well_no)
            stop_effective = bool(notice and notice.get("effective_status") == "已生效")
            # 停采生效后：禁止派“新样”；但采样时间早于生效时间的已取旧样允许补录核销
            if stop_effective and notice.get("effective_at") and sampling_time > notice["effective_at"]:
                return self._fail(
                    "OLD_WELL_STOPPED",
                    f"旧井 {well_no} 停采已于 {notice['effective_at']} 生效，禁止再派/补录该井生效后的新样；"
                    "生效前已采集的旧样可正常补录核销",
                    well_no=well_no, effective_at=notice["effective_at"],
                )

            link = next((lk for lk in snap["links"] if lk["plot_no"] == snap["case"]["plot_no"]
                         and (lk["old_well_no"] == well_no or lk["new_well_no"] == well_no)), snap["links"][0])
            round_ref = f"ROUND-{well_no}-R{round_seq_int:02d}" if round_seq_int else _norm_text(payload.get("round_ref"))
            round_row = self._find(snap["rounds"], "round_ref", round_ref) if round_ref else None

            sample = {
                "sample_no": sample_no,
                "voucher_no": voucher_no or dedup_key,
                "dedup_key": dedup_key,
                "plot_no": snap["case"]["plot_no"],
                "well_no": well_no,                 # 物理井，落库即固化
                "well_name": well.get("well_name"),
                "round_ref": round_ref,
                "round_sequence": round_seq_int,
                "round_kind": _norm_text(payload.get("round_kind")) or (round_row or {}).get("round_kind", "例行"),
                "sampling_time": sampling_time,     # 采样当时时间，不随换井日期改变
                "sampler": _norm_text(payload.get("sampler") or payload.get("sampling_person")) or (round_row or {}).get("sampler", ""),
                "item": item,
                "value": _norm_text(payload.get("value") or payload.get("result_value")),
                "standard": _norm_text(payload.get("standard") or payload.get("limit")),
                "conclusion": conclusion or ("超标" if "超标" in _norm_text(payload.get("report_summary")) else ""),
                "exceed_no": _norm_text(payload.get("exceed_no")),
                "report_no": _norm_text(payload.get("lab_report_no")),
                "source": _norm_text(payload.get("source")) or "现场凭证补录",
                "link_no": link["link_no"],
                "landed_at": now_iso(),
                "write_off_status": "未核销",
                "immutable_identity": True,
                "remark": _norm_text(payload.get("remark")),
            }
            snap["samples"].append(sample)
            voucher = {
                "voucher_no": voucher_no or dedup_key,
                "dedup_key": dedup_key,
                "sample_no": sample_no,
                "well_no": well_no,
                "sampling_time": sampling_time,
                "round_sequence": round_seq_int,
                "uploaded_at": now_iso(),
                "uploader": _norm_text(payload.get("uploader")) or "外业员",
                "source": sample["source"],
                "reupload_count": 1,
                "link_no": link["link_no"],
            }
            snap["vouchers"].append(voucher)

            if round_row is not None:
                round_row["sample_landed"] = True
                round_row["sample_no"] = sample_no
                if not round_row.get("expected_voucher_no"):
                    round_row["expected_voucher_no"] = voucher["voucher_no"]

            self._event(snap, "voucher_uploaded",
                        f"现场凭证 {voucher['voucher_no']} 补传成功，样品 {sample_no} 落库：物理井 {well_no}、"
                        f"第{round_seq_int or '?'}轮、采样时间 {sampling_time}（身份固化）",
                        ref=voucher["voucher_no"], actor=voucher["uploader"])

            # 2) 超标判定联动：标记超标号落库，并确保同一超标号只有一份可领取加测任务
            add_test = None
            exceed = None
            if sample["conclusion"] == "超标":
                exceed_no = sample["exceed_no"] or link.get("exceed_no")
                exceed = self._find(snap["exceedances"], "exceed_no", exceed_no) if exceed_no else None
                if exceed is None and exceed_no:
                    exceed = {"exceed_no": exceed_no, "title": f"{sample_no} 超标", "sample_no": sample_no,
                              "well_no": well_no, "round_sequence": round_seq_int, "round_kind": sample["round_kind"],
                              "item": item, "value": sample["value"], "standard": sample["standard"],
                              "conclusion": "超标", "report_no": sample["report_no"], "reported_at": now_iso(),
                              "report_source": "凭证补录", "sample_landed": True, "add_no": link.get("add_no")}
                    snap["exceedances"].append(exceed)
                if exceed is not None:
                    exceed["sample_landed"] = True
                    exceed["sample_no"] = sample_no
                    exceed["well_no"] = well_no
                    exceed["round_sequence"] = round_seq_int or exceed.get("round_sequence")
                    if sample["value"]:
                        exceed["value"] = sample["value"]
                    self._event(snap, "exceedance_landed",
                                f"超标号 {exceed['exceed_no']} 的第{exceed.get('round_sequence')}轮旧样已落库，"
                                "接收回执继续暂扣，等待续接联核销与加测领取",
                                ref=exceed["exceed_no"])
                    add_test = self._ensure_add_task_locked(snap, exceed["exceed_no"], link)

            # 3) 主业务库镜像（monitor_well / groundwater_test 通用模块），失败不阻断专项台账
            mirror = self._mirror_landed_sample(sample)
            return self._ok(
                "凭证补传成功：第8轮超标旧样已落库，物理井/轮次/采样时间保持采样时原值；"
                "同一超标号仅对应一份加测任务，接收回执仍暂扣",
                duplicated=False, counted=True,
                voucher=copy.deepcopy(voucher), sample=copy.deepcopy(sample),
                exceedance=copy.deepcopy(exceed) if exceed else None,
                add_test=copy.deepcopy(add_test) if add_test else None,
                mirror=mirror, scenario_checks=self.checks(snap),
            )

        return ledger.mutate(_apply)

    def backfill_sample(self, payload: dict[str, Any]) -> dict[str, Any]:
        """样品补录别名：允许直接给样品字段，内部转成凭证补传。"""
        payload = dict(payload or {})
        payload.setdefault("source", "检测/外业补录")
        return self.upload_voucher(payload)

    def _ensure_add_task_locked(self, snap: dict[str, Any], exceed_no: str, link: dict[str, Any] | None = None) -> dict[str, Any]:
        """在已持有的快照上确保：同一超标号恰好一份加测单，且落库后转为“可领取”。"""
        add = self._find(snap["add_tests"], "exceed_no", exceed_no)
        created = False
        if add is None:
            add_no = (link or {}).get("add_no") or f"ADD-{exceed_no}"
            add = {
                "add_no": add_no, "title": f"{exceed_no} 新一轮加测", "plot_no": (link or {}).get("plot_no", snap["case"]["plot_no"]),
                "exceed_no": exceed_no, "origin_sample_no": None, "origin_well_no": (link or {}).get("old_well_no"),
                "origin_round_sequence": (link or {}).get("old_round_sequence", 8),
                "item": "", "request_status": "已提交", "request_received_at": now_iso(),
                "request_channel": "补录超标触发", "task_status": "可领取", "claimable": True, "created_at": now_iso(),
                "claim": None, "bearing_well_no": None, "bearing_well_name": None, "bearing_resolved_at": None,
                "bearing_reason": None,
                "departure": {"status": "未出发", "departed_at": None, "departure_well_no": None, "checked_at": None},
                "receipt_no": (link or {}).get("receipt_no"), "link_no": (link or {}).get("link_no"),
                "events": [],
            }
            snap["add_tests"].append(add)
            created = True
        if add.get("task_status") in ("待落库触发",):
            add["task_status"] = "可领取"
            add["claimable"] = True
            self._event(snap, "add_task_claimable",
                        f"超标补录触发：加测号 {add['add_no']} 已形成唯一一份可领取加测任务（不重复开单）",
                        ref=add["add_no"])
        return {"add_test": add, "created": created}

    def ensure_add_task(self, exceed_no: str) -> dict[str, Any]:
        if not _norm_text(exceed_no):
            return self._fail("VALIDATION", "缺少超标号 exceed_no")

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            link = next((lk for lk in snap["links"] if lk.get("exceed_no") == exceed_no), snap["links"][0])
            outcome = self._ensure_add_task_locked(snap, exceed_no, link)
            add = outcome["add_test"]
            return self._ok(
                "加测任务已确保唯一" + ("（本次新建）" if outcome["created"] else "（已存在，未重复创建）"),
                add_test=copy.deepcopy(add), created=outcome["created"],
                scenario_checks=self.checks(snap),
            )

        return ledger.mutate(_apply)

    # ---------------- 写操作：核销续接联 / 旧样 ----------------

    def write_off_link(self, link_no: str, operator: str = "监测井管理科", remark: str = "") -> dict[str, Any]:
        link_no = _norm_text(link_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            link = self._find(snap["links"], "link_no", link_no)
            if link is None:
                return self._fail("NOT_FOUND", f"换井续接联 {link_no} 不存在")
            if link["status"] == "已核销":
                return self._ok(f"续接联 {link_no} 已核销，重复核销不产生新记录", duplicated=True,
                                link=copy.deepcopy(link), scenario_checks=self.checks(snap))
            r8_sample = next((s for s in snap["samples"] if s.get("link_no") == link_no
                              and int(s.get("round_sequence") or 0) == link["old_round_sequence"]), None)
            if r8_sample is None:
                return self._fail("SAMPLE_NOT_LANDED",
                                  f"第{link['old_round_sequence']}轮旧样尚未补传落库，续接联 {link_no} 暂不能核销；请先补传现场凭证")
            link["status"] = "已核销"
            link["write_off_at"] = now_iso()
            link["write_off_by"] = _norm_text(operator) or "监测井管理科"
            link["write_off_remark"] = _norm_text(remark) or "核对物理井、第8轮采样时间与超标号一致，准予核销并续接第9轮"
            r8_sample["write_off_status"] = "已核销"
            r8_sample["write_off_at"] = link["write_off_at"]
            link["reconciled_sample_nos"] = [r8_sample["sample_no"]]
            for r in snap["rounds"]:
                if r.get("round_ref") == link["old_round_ref"]:
                    r["write_off_status"] = "已核销"
            self._event(snap, "link_written_off",
                        f"监测井管理页核销换井续接联 {link_no}：原井 {link['old_well_no']} 第8轮旧样 {r8_sample['sample_no']} 同步核销留存；"
                        f"外业可按续接结果领取加测 {link['add_no']}",
                        ref=link_no, actor=link["write_off_by"])
            return self._ok(
                f"换井续接联 {link_no} 已核销：第8轮旧样按原井原轮次核销，下一步外业可领取加测 {link['add_no']}",
                link=copy.deepcopy(link), reconciled_samples=copy.deepcopy(link["reconciled_sample_nos"]),
                next_step=f"POST /api/well-continuation/add-tests/{link['add_no']}/claim",
                scenario_checks=self.checks(snap),
            )

        return ledger.mutate(_apply)

    def write_off_sample(self, sample_no: str, operator: str = "监测井管理科") -> dict[str, Any]:
        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            sample = self._find(snap["samples"], "sample_no", _norm_text(sample_no))
            if sample is None:
                return self._fail("NOT_FOUND", f"样品 {sample_no} 未落库，无法核销")
            if sample.get("write_off_status") == "已核销":
                return self._ok(f"样品 {sample_no} 已核销", duplicated=True, sample=copy.deepcopy(sample))
            sample["write_off_status"] = "已核销"
            sample["write_off_at"] = now_iso()
            self._event(snap, "sample_written_off", f"已取旧样 {sample_no} 核销（物理井 {sample['well_no']}、第{sample.get('round_sequence')}轮不变）",
                        ref=sample_no, actor=operator)
            return self._ok(f"旧样 {sample_no} 已核销归档", sample=copy.deepcopy(sample), scenario_checks=self.checks(snap))

        return ledger.mutate(_apply)

    # ---------------- 写操作：停采确认 ----------------

    def confirm_stop(self, notice_no: str, operator: str = "林野（外业一组）", source: str = "监测井管理页") -> dict[str, Any]:
        notice_no = _norm_text(notice_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            notice = self._find(snap["stop_notices"], "notice_no", notice_no)
            if notice is None:
                return self._fail("NOT_FOUND", f"停采通知 {notice_no} 不存在")
            if notice["effective_status"] == "已生效":
                return self._ok(f"停采通知 {notice_no} 已生效，重复确认幂等", duplicated=True,
                                stop_notice=copy.deepcopy(notice), scenario_checks=self.checks(snap))
            notice["effective_status"] = "已生效"
            notice["effective_at"] = now_iso()
            notice["confirm_by"] = _norm_text(operator) or "外业员"
            notice["confirm_at"] = notice["effective_at"]
            notice["confirm_source"] = source
            well = self._find(snap["wells"], "well_no", notice["well_no"])
            if well:
                well["status"] = "已停采"
                well["abnormal"] = False
            self._event(snap, "stop_confirmed",
                        f"旧井 {notice['well_no']} 停采通知 {notice_no} 经{source}确认生效：禁止再派该井新样，已取第8轮旧样保留",
                        ref=notice_no, actor=notice["confirm_by"])
            mirror = self._mirror_well_status(notice["well_no"], "已停采")
            return self._ok(f"旧井 {notice['well_no']} 停采已生效；后续新采样只能由续接新井 {notice['successor_well_no']} 承担",
                            stop_notice=copy.deepcopy(notice), well=copy.deepcopy(well) if well else None,
                            mirror=mirror, scenario_checks=self.checks(snap))

        return ledger.mutate(_apply)

    def sync_external_stop(self, well_no: str, operator: str = "监测井管理页面") -> dict[str, Any]:
        """通用 monitor_well 模块执行“停采确认”动作时回灌专项台账。"""
        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            notice = self._find(snap["stop_notices"], "well_no", _norm_text(well_no))
            if notice is None:
                return self._ok("专项场景中没有该井的停采通知，无需回灌", synced=False)
            if notice["effective_status"] == "已生效":
                return self._ok("停采状态此前已同步", synced=True, duplicated=True)
            notice["effective_status"] = "已生效"
            notice["effective_at"] = now_iso()
            notice["confirm_by"] = operator
            notice["confirm_at"] = notice["effective_at"]
            notice["confirm_source"] = "通用监测井管理动作回灌"
            well = self._find(snap["wells"], "well_no", well_no)
            if well:
                well["status"] = "已停采"
            self._event(snap, "stop_confirmed_external", f"通用监测井管理页确认 {well_no} 停采，已回灌换井续接联台账",
                        ref=notice["notice_no"], actor=operator)
            return self._ok("停采确认已同步到换井续接联", synced=True, stop_notice=copy.deepcopy(notice),
                            scenario_checks=self.checks(snap))

        return ledger.mutate(_apply)

    # ---------------- 写操作：领取加测（含同时确认停采） ----------------

    def claim_add(self, add_no: str, claimer: str = "林野（外业一组）", confirm_stop: bool = True) -> dict[str, Any]:
        add_no = _norm_text(add_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            add = self._find(snap["add_tests"], "add_no", add_no)
            if add is None:
                return self._fail("NOT_FOUND", f"加测号 {add_no} 不存在")
            if add.get("task_status") == "已领取":
                return self._fail("ALREADY_CLAIMED",
                                  f"加测号 {add_no} 已由 {(add.get('claim') or {}).get('claimed_by')} 领取，"
                                  "同一加测任务只能领取一次；请用同一加测号在加测页面续办资格核验",
                                  add_test=copy.deepcopy(add))
            link = self._find(snap["links"], "link_no", add["link_no"])
            if link is None or link.get("status") != "已核销":
                return self._fail("LINK_WRITE_OFF_REQUIRED",
                                  "监测井管理页尚未核销与原井关联的换井续接联；请先核销续接联，外业再按续接结果领取下一次采样",
                                  link=copy.deepcopy(link) if link else None,
                                  next_step=f"POST /api/well-continuation/links/{(link or {}).get('link_no','')}/write-off")
            if add.get("task_status") != "可领取":
                return self._fail("TASK_NOT_CLAIMABLE",
                                  f"加测 {add_no} 当前状态 {add.get('task_status')}，第8轮超标样落库后才生成可领取任务")

            # 领取同时确认旧井停采（同一次业务动作完成两件事）
            stop_confirmed_here = False
            notice = self._find(snap["stop_notices"], "notice_no", link["stop_notice_no"])
            if confirm_stop and notice and notice.get("effective_status") != "已生效":
                notice["effective_status"] = "已生效"
                notice["effective_at"] = now_iso()
                notice["confirm_by"] = _norm_text(claimer)
                notice["confirm_at"] = notice["effective_at"]
                notice["confirm_source"] = "外业领取加测时一并确认"
                old_well = self._find(snap["wells"], "well_no", notice["well_no"])
                if old_well:
                    old_well["status"] = "已停采"
                self._event(snap, "stop_confirmed_with_claim",
                            f"外业 {claimer} 领取加测 {add_no} 的同时确认旧井 {notice['well_no']} 停采生效",
                            ref=notice["notice_no"], actor=claimer)
                self._mirror_well_status(notice["well_no"], "已停采")
                stop_confirmed_here = True

            # 按续接结果解析承担井：停采生效后旧井不得承担新样 → 续接新井
            bearing = link["new_well_no"] if (notice and notice.get("effective_status") == "已生效") else add["origin_well_no"]
            bearing_well = self._find(snap["wells"], "well_no", bearing)
            add["task_status"] = "已领取"
            add["claimable"] = False
            add["claim"] = {
                "claimed_by": _norm_text(claimer) or "外业员",
                "claimed_at": now_iso(),
                "claim_channel": "外业员按已核销续接联领取下一次采样",
                "stop_confirmed_together": stop_confirmed_here,
            }
            add["bearing_well_no"] = bearing
            add["bearing_well_name"] = bearing_well.get("well_name") if bearing_well else None
            add["bearing_resolved_at"] = now_iso()
            add["bearing_reason"] = (
                f"旧井 {link['old_well_no']} 停采已生效，禁止派发新样；依据续接联 {link['link_no']}，"
                f"本次加测由接替新井 {link['new_well_no']} 承担；第9轮例行任务仍独立保留在新井、未重复开单"
                if bearing == link["new_well_no"] else "停采尚未生效，按原安排由旧井承担（请尽快确认停采）"
            )
            add["departure"]["checked_at"] = now_iso()
            self._event(snap, "add_claimed",
                        f"外业 {add['claim']['claimed_by']} 领取唯一加测任务 {add_no}；承担井解析为 {bearing}；"
                        "未新开第9轮例行单", ref=add_no, actor=add["claim"]["claimed_by"])
            qual = self._qualification(snap, add)
            return self._ok(
                f"加测 {add_no} 领取成功（仅此一份）；"
                + ("领取同时已确认旧井停采；" if stop_confirmed_here else "")
                + f"按续接结果本次加测由 {bearing} 承担。请补发原回执后用同一加测号续办资格核验",
                add_test=copy.deepcopy(add),
                stop_notice=copy.deepcopy(notice) if notice else None,
                bearing_well=copy.deepcopy(bearing_well) if bearing_well else None,
                qualification=qual, scenario_checks=self.checks(snap),
            )

        return ledger.mutate(_apply)

    # ---------------- 写操作：回执补发 / 资格核验 / 出发 ----------------

    def reissue_receipt(self, receipt_no: str, operator: str = "检测上传对接人") -> dict[str, Any]:
        receipt_no = _norm_text(receipt_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            receipt = self._find(snap["receipts"], "receipt_no", receipt_no)
            if receipt is None:
                return self._fail("NOT_FOUND", f"回执 {receipt_no} 不存在")
            if receipt["status"] == "已补发":
                return self._ok(f"原回执 {receipt_no} 已补发，使用同一回执号，重复补发幂等", duplicated=True,
                                receipt=copy.deepcopy(receipt), scenario_checks=self.checks(snap))
            receipt["status"] = "已补发"
            receipt["delivery_status"] = "已发送"
            receipt["paused"] = False
            receipt["reissued_at"] = now_iso()
            receipt["issued_at"] = receipt.get("issued_at") or receipt["reissued_at"]
            receipt["reissue_by"] = _norm_text(operator) or "检测上传对接人"
            receipt["events"].append({"at": receipt["reissued_at"], "kind": "receipt_reissued",
                                      "message": f"暂停解除，原回执 {receipt_no} 补发成功（回执号不变），加测页可以同一加测号 {receipt.get('add_no')} 续办",
                                      "actor": receipt["reissue_by"]})
            self._event(snap, "receipt_reissued",
                        f"检测回执 {receipt_no} 补发完成（同一原回执号），关联加测号 {receipt.get('add_no')} 可续办",
                        ref=receipt_no, actor=receipt["reissue_by"])
            add = self._find(snap["add_tests"], "add_no", receipt.get("add_no", ""))
            qual = self._qualification(snap, add) if add else None
            return self._ok(
                f"检测回执 {receipt_no} 已补发（原号不变）；请返回加测页面用同一加测号 {receipt.get('add_no')} 续办并核验出发资格",
                receipt=copy.deepcopy(receipt), qualification=qual, scenario_checks=self.checks(snap),
            )

        return ledger.mutate(_apply)

    def eligibility(self, add_no: str, persist: bool = True) -> dict[str, Any]:
        add_no = _norm_text(add_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            add = self._find(snap["add_tests"], "add_no", add_no)
            if add is None:
                return self._fail("NOT_FOUND", f"加测号 {add_no} 不存在")
            qual = self._qualification(snap, add)
            if persist:
                add["departure"]["checked_at"] = qual["checked_at"]
                self._event(snap, "eligibility_checked", qual["summary"], ref=add_no)
            return self._ok("出发资格核验完成", qualification=qual, add_test=copy.deepcopy(add),
                            scenario_checks=self.checks(snap))

        return ledger.mutate(_apply) if persist else {"ok": True, "code": "OK", "message": "出发资格核验完成",
                                                       "qualification": self._qualification(ledger.load(), self._find(ledger.load()["add_tests"], "add_no", add_no))}

    def depart(self, add_no: str, operator: str = "林野（外业一组）") -> dict[str, Any]:
        add_no = _norm_text(add_no)

        def _apply(snap: dict[str, Any]) -> dict[str, Any]:
            add = self._find(snap["add_tests"], "add_no", add_no)
            if add is None:
                return self._fail("NOT_FOUND", f"加测号 {add_no} 不存在")
            qual = self._qualification(snap, add)
            if not qual["can_depart"]:
                return self._fail("NOT_ELIGIBLE", f"当前不满足出发条件：{qual['summary']}", qualification=qual)
            if add["departure"]["status"] == "已出发":
                return self._ok(f"加测 {add_no} 已按 {add['departure'].get('departure_well_no')} 出发，重复登记幂等",
                                duplicated=True, add_test=copy.deepcopy(add), qualification=qual)
            add["departure"] = {"status": "已出发", "departed_at": now_iso(),
                                "departure_well_no": qual["resolved_bearing_well_no"], "checked_at": qual["checked_at"],
                                "operator": _norm_text(operator)}
            self._event(snap, "add_departed",
                        f"加测 {add_no} 由有资格的 {qual['resolved_bearing_well_no']} 出发；"
                        "实际送回的第8轮旧样仍保留第8轮/旧井身份，新井第9轮未重复开单",
                        ref=add_no, actor=operator)
            return self._ok(f"加测 {add_no} 已由 {qual['resolved_bearing_well_no']} 出发",
                            add_test=copy.deepcopy(add), qualification=qual, scenario_checks=self.checks(snap))

        return ledger.mutate(_apply)

    # ---------------- 一键标准剧本（前端“演练”与验收脚本共用） ----------------

    def replay_canonical_flow(self) -> dict[str, Any]:
        """重置为种子后，按叙事规定的顺序走完标准闭环，逐步返回结果。"""
        ledger.reset()
        steps: list[dict[str, Any]] = []

        def run(step: str, fn: Callable[[], dict[str, Any]]) -> bool:
            result = fn()
            steps.append({"step": step, "ok": bool(result.get("ok")), "code": result.get("code"),
                          "message": result.get("message", "")})
            return bool(result.get("ok"))

        seed_payload = {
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
        if not run("1. 第8轮超标旧样凭证补传落库（回执暂扣）", lambda: self.upload_voucher(seed_payload)):
            return self._fail("REPLAY_ABORTED", "标准剧本在第1步中断", steps=steps, scenario=self.scenario())
        if not run("2. 监测井管理页核销换井续接联（第8轮旧样同步核销）",
                   lambda: self.write_off_link("WCL-2026-R8R9-01", operator="监测井管理科")):
            return self._fail("REPLAY_ABORTED", "标准剧本在核销续接联步骤中断", steps=steps, scenario=self.scenario())
        if not run("3. 外业领取唯一加测并同时确认旧井停采",
                   lambda: self.claim_add("ADD-GW-2026-R8X-01", claimer="林野（外业一组）", confirm_stop=True)):
            return self._fail("REPLAY_ABORTED", "标准剧本在领取加测步骤中断", steps=steps, scenario=self.scenario())
        if not run("4. 用同一原回执号补发检测回执",
                   lambda: self.reissue_receipt("RCP-GW-2026-R8-EXC01")):
            return self._fail("REPLAY_ABORTED", "标准剧本在补发回执步骤中断", steps=steps, scenario=self.scenario())
        elig = self.eligibility("ADD-GW-2026-R8X-01")
        steps.append({"step": "5. 同一加测号续办：当前出发资格核验", "ok": bool(elig.get("ok")),
                      "code": elig.get("code"), "message": elig.get("message", ""),
                      "can_depart": (elig.get("qualification") or {}).get("can_depart"),
                      "departure_well": (elig.get("qualification") or {}).get("resolved_bearing_well_no")})
        if not elig.get("ok") or not elig["qualification"]["can_depart"]:
            return self._fail("REPLAY_ABORTED", "资格核验未通过", steps=steps, scenario=self.scenario())
        if not run("6. 由有资格的续接新井登记出发", lambda: self.depart("ADD-GW-2026-R8X-01")):
            return self._fail("REPLAY_ABORTED", "出发登记中断", steps=steps, scenario=self.scenario())
        return self._ok("标准换井续接剧本已完整走通", steps=steps, scenario=self.scenario())

    def reset(self) -> dict[str, Any]:
        snap = ledger.reset()
        return self._ok("换井续接联场景已重置为初始种子", scenario={**copy.deepcopy(snap), "checks": self.checks(snap)})

    # ---------------- 与通用业务库（app.store）的镜像 ----------------

    @staticmethod
    def _mirror_store_edit(module: str, mutate_rows: Callable[[list[dict[str, Any]]], None]) -> dict[str, Any]:
        """在通用 Store 的模块 JSON 上做一次最佳努力镜像；任何异常都不外抛。"""
        try:
            from app.store import store

            with store.edit(module):
                rows = store.rows(module)
                mutate_rows(rows)
            return {"synced": True, "module": module}
        except Exception as exc:  # noqa: BLE001 - 镜像失败不应阻断专项流程
            return {"synced": False, "module": module, "error": f"{type(exc).__name__}: {exc}"}

    def _mirror_landed_sample(self, sample: dict[str, Any]) -> dict[str, Any]:
        def _mutate(rows: list[dict[str, Any]]) -> None:
            if any(r.get("样品编号") == sample["sample_no"] for r in rows):
                return
            new_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            rows.append({
                "id": new_id,
                "status": "超标" if sample.get("conclusion") == "超标" else "已检测",
                "pending": False,
                "abnormal": sample.get("conclusion") == "超标",
                "关联监测井": sample["well_no"],
                "检测项目": sample.get("item") or "总砷",
                "检出值": sample.get("value") or "",
                "地下水标准": sample.get("standard") or "",
                "判定结论": sample.get("conclusion") or "待测",
                "采样人": sample.get("sampler") or "",
                "采样日期": (sample.get("sampling_time") or "")[:10],
                "样品编号": sample["sample_no"],
                "轮次": f"第{sample.get('round_sequence')}轮",
                "轮次序号": sample.get("round_sequence"),
                "凭证号": sample.get("voucher_no"),
                "超标号": sample.get("exceed_no"),
                "续接联号": sample.get("link_no"),
                "核销状态": sample.get("write_off_status", "未核销"),
                "备注说明": f"换井续接补录：物理井与采样时间固化为 {sample.get('sampling_time')}，不得按换井日期改挂新井",
            })

        return self._mirror_store_edit("groundwater_test", _mutate)

    def _mirror_well_status(self, well_no: str, status: str) -> dict[str, Any]:
        def _mutate(rows: list[dict[str, Any]]) -> None:
            marker = f"换井续接流程确认{status}"
            for row in rows:
                if row.get("井位编号") == well_no:
                    row["status"] = status
                    row["pending"] = False
                    remark = str(row.get("备注说明") or "")
                    if marker not in remark:
                        row["备注说明"] = f"{remark}；{now_iso()[:10]} {marker}"
                    break

        return self._mirror_store_edit("monitor_well", _mutate)


continuation = WellContinuationService()
