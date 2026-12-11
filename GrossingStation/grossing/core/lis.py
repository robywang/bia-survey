"""LIS / 病理追蹤系統介接層。

醫院端介面規格（HIS/LIS 資訊室提供）確定後，只需實作 RestLIS（或新增 HL7/DB adapter）
內的三個方法，UI 不需更動：
    lookup(barcode)          掃檢體條碼 → 病患 + 病理號 + 管號資訊
    history(chart_no, days)  病患近 N 天病理號 / 過往報告
    push_case(payload)       將外觀描述、繪圖、包埋盒明細、照片路徑回傳病理報告系統
"""
from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path


class LISError(Exception):
    pass


class LISAdapter:
    def lookup(self, barcode: str) -> dict: ...
    def history(self, chart_no: str, days: int) -> list[dict]: ...
    def push_case(self, payload: dict) -> str: ...


class MockLIS(LISAdapter):
    """展示 / 測試用：依條碼內容產生固定的假資料。條碼格式示範：S115-00123-2（病理號-管號）。"""

    NAMES = ["王小明", "陳美玲", "林志強", "張淑芬", "李建華", "黃雅婷", "吳俊傑", "劉怡君"]
    SITES = ["Breast, left", "Stomach", "Colon, sigmoid", "Lung, RUL", "Skin, back", "Thyroid, right lobe"]

    def lookup(self, barcode: str) -> dict:
        barcode = barcode.strip().upper()
        if not barcode:
            raise LISError("條碼空白")
        parts = barcode.rsplit("-", 1)
        if len(parts) == 2 and parts[1].isdigit():
            path_no, tube = parts[0], int(parts[1])
        else:
            path_no, tube = barcode, 1
        h = int(hashlib.md5(path_no.encode()).hexdigest(), 16)
        return {
            "barcode": barcode,
            "pathology_no": path_no,
            "tube_no": tube,
            "tube_total": max(1 + h % 3, tube),
            "chart_no": f"{h % 10**7:07d}",
            "name": self.NAMES[h % len(self.NAMES)],
            "sex": "F" if h % 2 else "M",
            "age": str(25 + h % 60),
            "dept": ["一般外科", "胸腔外科", "大腸直腸外科", "皮膚科"][h % 4],
            "doctor": ["Dr. Lee", "Dr. Chen", "Dr. Wang"][h % 3],
            "site": self.SITES[(h + tube) % len(self.SITES)],
            "signed_in": 1,
        }

    def history(self, chart_no: str, days: int) -> list[dict]:
        h = int(chart_no or "0")
        today = datetime.now()
        out = []
        for i in range(h % 3):
            d = today - timedelta(days=i + 1)
            if (today - d).days <= days:
                out.append({"date": d.strftime("%Y-%m-%d"), "pathology_no": f"S{d:%y}-{(h + i) % 99999:05d}",
                            "site": self.SITES[(h + i) % len(self.SITES)], "diagnosis": "（報告未發）" if i == 0 else
                            "Benign, see report"})
        return out

    def push_case(self, payload: dict) -> str:
        return "mock: OK"


class RestLIS(LISAdapter):
    """REST/JSON 介接範本。端點名稱依院方實際 API 調整。"""

    def __init__(self, base_url: str, timeout: float = 5):
        self.base, self.timeout = base_url.rstrip("/"), timeout

    def _req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode() or "{}")
        except Exception as e:  # noqa: BLE001
            raise LISError(f"LIS 連線失敗：{e}") from e

    def lookup(self, barcode):
        return self._req("GET", f"/specimen/{urllib.request.quote(barcode)}")

    def history(self, chart_no, days):
        return self._req("GET", f"/patient/{chart_no}/pathology?days={days}").get("items", [])

    def push_case(self, payload):
        self._req("POST", f"/pathology/{payload['pathology_no']}/gross", payload)
        return "REST: OK"


def make_lis(cfg: dict) -> LISAdapter:
    c = cfg["lis"]
    if c["backend"] == "rest":
        return RestLIS(c["base_url"], c.get("timeout_sec", 5))
    return MockLIS()


def export_case(storage, lis: LISAdapter, outbox: Path, image_dir: Path, pathology_no: str) -> tuple[Path, str]:
    """組合回傳病理報告系統的資料，寫到 outbox（指定位置），並呼叫 LIS.push_case。"""
    case = storage.get_case(pathology_no)
    cass_all = storage.cassettes(pathology_no, include_deleted=True)
    events = storage.cassette_events(pathology_no)
    case_dir = outbox / pathology_no
    case_dir.mkdir(parents=True, exist_ok=True)
    imgs = []
    for im in storage.images(pathology_no):
        item = {"kind": im["kind"], "original": im["original_path"], "note": im["note"]}
        for key in ("rendered_path", "annotation_path"):
            if im[key] and Path(im[key]).exists():
                dst = case_dir / Path(im[key]).name
                shutil.copy2(im[key], dst)
                item[key.replace("_path", "")] = str(dst)
        imgs.append(item)
    payload = {
        "pathology_no": pathology_no,
        "chart_no": case["chart_no"],
        "gross_description": case["gross_text"],
        "residual_specimen": case["residual"] or "未選擇",           # 檢體全包 / 有剩餘檢體
        "cassettes": [dict(code=c["code"], pieces=c["pieces"], description=c["description"],
                           decal=bool(c["decal"])) for c in cass_all if not c["deleted"]],   # 包埋盒總明細
        "cassette_count": sum(1 for c in cass_all if not c["deleted"]),
        "decal_cassettes": [c["code"] for c in cass_all if c["decal"] and not c["deleted"]],  # 脫鈣註記
        "deleted_cassettes": [dict(code=e["code"], at=e["at"], note=e["note"]) for e in events if e["event"] == "刪除"],
        "reprocess_log": [dict(code=e["code"], event=e["event"], at=e["at"], note=e["note"])
                          for e in events if e["event"] in ("重脫鈣", "重脫水")],
        "images": imgs,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
    }
    out = case_dir / "gross_report.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # 包埋盒號碼另存成 CSV，方便包埋盒印字機 / 報告系統讀取
    (case_dir / "cassettes.csv").write_text(
        "pathology_no,cassette,pieces,decal,description\n" + "".join(
            f"{pathology_no},{c['code']},{c['pieces']},{int(c['decal'])},\"{c['description']}\"\n"
            for c in payload["cassettes"]), encoding="utf-8-sig")
    msg = lis.push_case(payload)
    storage.update_case(pathology_no, sent_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return out, msg
