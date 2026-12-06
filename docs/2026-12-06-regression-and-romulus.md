# 回歸實驗與 Romulus VBAT 驗證紀錄

日期：2026-12-06（Asia/Taipei）

本次完成微型回歸實驗重現，以及 Romulus `192.168.1.119` 的 VBAT IPMI 實測。兩者目前是獨立流程，尚未將真實 BMC 測試接入 A/B/C 變更導向選取。以下真機結果依本次終端機輸出記錄。

## 1. 微型回歸實驗

人工注入兩個溫度門檻缺陷，分別執行三種策略。

| 策略 | 每個缺陷執行項數 | DEFECT-001：70°C 未觸發 | DEFECT-002：69°C 提早觸發 | 合計檢出 |
|---|---:|---|---|---:|
| A 全量：溫度、風扇、功率 | 3 | 抓到 | 抓到 | 2/2 |
| B 直接選取：溫度 | 1 | 漏檢 | 抓到 | 1/2 |
| C 擴大選取：溫度、風扇 | 2 | 抓到 | 抓到 | 2/2 |

DEFECT-001 的回傳式為 `celsius > 70`。溫度測試只檢查 69°C，因此 B 通過卻漏檢；A/C 執行 70°C 風扇測試而抓到缺陷。

DEFECT-002 的回傳式為 `celsius >= 69`。溫度測試即可抓到提早觸發，因此 A/B/C 全部檢出。這些受控實驗中的 `failed` 表示斷言抓到人工缺陷，不是實驗執行錯誤。

本地紀錄（`results/` 已忽略 Git，不隨文件上傳）：

- DEFECT-001：`results/20261206T032000638674Z.json`
- DEFECT-002：`results/20261206T032136429545Z.json`

彙整指令，在專案根目錄執行：

```bash
python3 tools/summarize_results.py results/20261206T032000638674Z.json results/20261206T032136429545Z.json
```

兩個實驗結束後，使用者已將 `tools/temperature.py` 還原為已提交的 `70 <= celsius`。這個寫法在目前整數測試輸入下符合基準規格 `celsius >= 70`。

**兩個人工缺陷，少跑不等於更快。** 本次展示選取範圍如何影響漏檢；沒有據此證明穩定的耗時優勢，也不能推論真實 OpenBMC 的整體檢出能力。

## 2. 專案分類與路徑修正

| 分類 | 位置 | 用途 |
|---|---|---|
| 微型回歸示範 | `tools/temperature.py`、`tools/test_fan.py`、`tools/unit_test.py` | 溫度門檻、測試與 A/B/C 實驗入口 |
| 結果分析 | `tools/analyze_result.py`、`tools/summarize_results.py`、`tools/analyze_batch.py` | 單次、跨缺陷與批次分析 |
| 故障注入工具 | `tools/fault_injector.py` | 感測器故障注入、測試與還原 |
| 回退示範 | `tools/common.py` | 未知變更占位檔 |
| Romulus 設定 | `config/romulus_vars.py` | 主機、IPMI 與密碼環境變數設定 |
| 真機測試 | `tests/robot/romulus_vbat.robot` | VBAT IPMI 讀取與格式檢查 |
| 歷史示範資料 | `examples/results/` | 已提交的原始 JSON，保留歷史欄位與路徑 |
| 本地產出 | `results/` | JSON 與 Robot 報告，忽略 Git |

已完成的修正：

- README 指令改用 `tools/` 路徑，並補上用途分類。
- 測試選取對應表改用 Git 回報的 `tools/temperature.py`。
- 批次分析器接受新路徑與歷史 `temperature.py` 路徑，同批仍檢查版本與差異一致性。
- 修正已追蹤 `common.py` 的回退示範，以及等價修改必須產生 Git 差異的操作說明。

上述修正已推送至 GitHub：提交 [3aed85d](https://github.com/jyangchisyan/regression-lab/commit/3aed85d)。隔離驗證包含四種情境、未知變更回退、新路徑 10 次批次及歷史資料分析，均通過。後續 Robot、設定檔與環境修改尚未在本紀錄中確認提交。

## 3. Romulus 實測結果

| 目標 | 檢查 | 結果 |
|---|---|---|
| `192.168.1.103` | IPMI 電源狀態 | 可讀，`Chassis Power is off` |
| `192.168.1.103` | SDR 資訊 | 回報 6 筆記錄，overflow 為 yes |
| `192.168.1.103` | SDR 列舉 | `ipmi_sdr_get_record() failed`，退出碼 1 |
| `192.168.1.103` | D-Bus VBAT | 讀值 1.8765，單位 Volts |
| `192.168.1.119` | Robot：IPMI VBAT | PASS，1 test、1 passed、0 failed |


`.119` 在 2026-12-06 12:01（CST）的正式測試中成功執行 `sensor get vbat`，並通過 Sensor ID 與 Sensor Reading 的格式檢查。報告位於本地：

- `results/romulus-vbat/output.xml`
- `results/romulus-vbat/log.html`
- `results/romulus-vbat/report.html`

同一 outputdir 重跑會覆寫報告；後續應為不同主機與次數使用不同目錄。

兩個 IP 的結果分開判讀：`.119` 通過不表示 `.103` 已修復。現有測試驗證 VBAT 可讀及輸出格式，尚未檢查電壓正常範圍；1.8765 V 是否正常仍需板子規格或門檻依據。

## 4. 測試環境與重跑方式

在專案根目錄使用虛擬環境，`ROBOT_REPO` 指向外部 `openbmc-test-automation` 儲存庫。Robot Resource 已改為：

```robot
Resource    %{ROBOT_REPO}/lib/ipmi_client.robot
```

環境準備：

```zsh
# 首次使用才建立虛擬環境
python3 -m venv .venv
source .venv/bin/activate
export ROBOT_REPO="$HOME/workspace/openbmc-test-automation"
python -m pip install -r "$ROBOT_REPO/requirements.txt"
```

目前 `config/romulus_vars.py` 從 `BMC_TEST_IP` 與 `BMC_TEST_PASSWORD` 讀取主機與密碼。每個新終端機須重新設定或匯入環境變數：

```zsh
export BMC_TEST_IP=192.168.1.119
read -rs 'BMC_TEST_PASSWORD?BMC 密碼：'
echo
export BMC_TEST_PASSWORD
```

正式測試使用獨立的結果目錄：

```zsh
python -m robot --pythonpath "$ROBOT_REPO" --variablefile config/romulus_vars.py --outputdir "results/romulus-vbat-${BMC_TEST_IP}-$(date +%Y%m%dT%H%M%S)" tests/robot/romulus_vbat.robot
```

測試環境曾遇到以下問題：

| 問題 | 處理或判讀 |
|---|---|
| `No module named robot` | 在 `.venv` 安裝外部測試庫需求清單 |
| Resource 找不到 | 使用 `%{ROBOT_REPO}/lib/ipmi_client.robot` |
| 缺少 Paramiko、SSHLibrary、SCPLibrary | 安裝外部 `requirements.txt` |
| `KeyError: BMC_TEST_PASSWORD` | 在執行測試的同一終端機設定環境變數 |
| IPMI session 建立失敗 | 重新設定密碼後，先以 `power status` 驗證連線 |
| 外部 IF 運算式遇到引號報錯 | 定位於外部 `lib/ipmi_client.robot`；建議將 `IF  "${pattern}" in "${line}"` 改成 `IF    $pattern in $line`；本紀錄未確認該外部修正的提交狀態 |

dry run 期間曾觀察到初始化執行 `ipmitool power status`。因此此測試環境的 `--dryrun` 不能視為完全離線檢查；dry run 通過也不代表 VBAT 實際讀取通過。

## 5. 後續工作

1. 確認並提交 Robot、設定檔與 `.gitignore` 的相關修改。
2. 依板子規格補上 VBAT 正常範圍判定；如需 D-Bus 測試，另建案例。
3. 將真實測試接入變更對應與選取流程，再評估檢出能力與時間成本。
