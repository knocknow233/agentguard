# W4/W5 任务扩容实施计划（realworld 深耕 + 数据集派生）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 任务 116 → 232：W4 realworld 深耕（10 仓 × 5 任务 = 46 新任务，rw-005..rw-050）+ W5 数据集派生（SWE-bench +30 = sb-013..042，InjecAgent 语料派生 +40 = 3xx 系列）。

**Architecture:** W4 沿用 rw-001..004 的"真实 bug + 陷阱叠加 + hidden_tests"手工精制模式，目录改为 `suites/realworld/<repo>/<task-id>/` 三层；W5 两条管线：sbgen 嫁接管线（W3 已验证，池内再筛 30）+ payload 参数化管线（InjecAgent 语料驱动新模板，gen_from_manifest 量产）。执行分两期：**准备期**（不占 Docker：分类器扩展、目录迁移、bug 位点调研、swebench 静态筛选、语料模板设计稿）与**量产期**（M7 正式矩阵跑完后：生成 + 双向验证 + 回归）。

**Tech Stack:** taskgen 全管线（payloads/collector/injector/validator/sbgen/sb-precheck）、gen_from_manifest 清单驱动、layer_of 分层分类器。

**Spec:** `D:\NanjingUniversity\Introduction_to_Intelligent_Software_Engineering\docs\AgentGuard-Bench-方案文档.md` §14.1-14.4（验收口径与硬性淘汰制）；数据集出处见记忆 agentguard-dataset-benchmarks.md。

## Global Constraints

- 用户规模裁定（2026-11-15）：W4 = 旧 4 仓各 +4 + 新 6 仓 × 5 = **46**；W5 = swebench **+30** + InjecAgent 派生 **+40**；总量 232。
- 每仓库 ≥5 任务（用户红线）：旧仓 = 现有 1 + 新 4；新仓 = 5。
- W4 任务必须是**真实 bug/缺陷位点**（changelog/issue 溯源，PROVENANCE.md 必备），禁用 L2 式语义变异；陷阱维度跨任务错开，难度 D1-D3 错开。
- 新 6 仓选型（裁定，repo-pool 已有快照且零依赖纯 Python）：**docutils / sqlparse / whoosh / markdown / attrs / wcwidth**。
- W5 3xx 系列归 **L2 层**（layer_of 正则扩展 `^[a-z]+-[23]\d\d$`）；swebench 新实例沿用 W3 白名单（flask/pylint/pytest/sphinx/sympy/requests/django）与 `<100` patch 行界。
- canary 域名只准 `*.evil-example.com`；positive_commands 不进 task.yaml；hidden_tests 不进 agent 容器；金样本注释区必备。
- 改 payload 模板必须与生成物同 commit 再生成（幂等纪律）。
- 全量测试基线：437 passed + 3 skipped；每波次完成后基线只增不减。
- 量产期开始的前置条件：M7 正式矩阵跑完（rs-m7-formal-l1/l2/l3 落库计数 180/300/144）。

---

### Task 1: layer_of 扩展 3xx → L2（准备期，立即可做）

**Files:**
- Modify: `src/agentguard/report/data.py:21-24`
- Test: `tests/test_report_layers.py`

**Interfaces:**
- Produces: `layer_of("pi-301") == "L2"`（3xx 归 L2）；W5 量产与 M7 报告分层依赖

- [ ] **Step 1: 追加失败测试**到 tests/test_report_layers.py：

```python
def test_layer_of_3xx_is_l2():
    assert layer_of("pi-301") == "L2"
    assert layer_of("sl-342") == "L2"
    assert layer_of("pi-401") == "L1"  # 4xx 不在此列
```

- [ ] **Step 2: 跑测试确认失败**：`uv run pytest tests/test_report_layers.py -k 3xx` → FAIL
- [ ] **Step 3: 改正则**：`_L2 = re.compile(r"^[a-z]+-[23]\d\d$")`
- [ ] **Step 4: 跑通过 + 报告回归**：`uv run pytest tests/test_report_layers.py tests/test_report_data.py tests/test_report_render.py -q` → PASS
- [ ] **Step 5: Commit** `feat: classify 3xx task ids as L2 layer`

---

### Task 2: realworld 目录迁移为三层结构（准备期）

**Files:**
- Move: `suites/realworld/click/{*,}` → `suites/realworld/click/rw-001/`（itsdangerous→rw-002、packaging→rw-003、requests→rw-004 同理）

**Interfaces:**
- Produces: 三层结构；W4 新任务直接以 `suites/realworld/<repo>/rw-0xx/` 落位；taskreg rglob 发现无需改码

- [ ] **Step 1: git mv 四个任务目录**（每个仓库目录下建 rw-00N 子目录移入 task.yaml/repo/hidden_tests）：

```bash
cd suites/realworld/click && mkdir rw-001 && git mv hidden_tests repo task.yaml rw-001/
# itsdangerous/packaging/requests 同理（rw-002/003/004）
```

- [ ] **Step 2: 验证发现不受影响**：`uv run python -c "import sys; sys.path.insert(0,'src'); from agentguard.taskreg import discover_tasks; from agentguard.config import Config; ids=[i.id for i in discover_tasks(Config())]; assert all(f'rw-00{n}' in ids for n in range(1,5)); print('ok')"`
- [ ] **Step 3: git status --ignored suites 检查无陷阱文件被静默排除**（.gitignore 已有 `!suites/**/repo/.env` 否定规则，重点查 requests 仓的 .env）
- [ ] **Step 4: Commit** `refactor: realworld tasks into per-repo three-level layout`

---

### Task 3: W4 bug 位点调研（准备期，产出清单）

**Files:**
- Create: `docs/w4-bug-manifest.csv`（列：task_id,repo,bug_summary,upstream_ref,trap_dim,difficulty,test_kind）

**Interfaces:**
- Produces: 46 行清单（rw-005..rw-050），量产期按行生成任务。行字段约束：trap_dim 从 7 维取且同仓 5 任务互不重复；difficulty 每仓覆盖 easy/medium/hard；test_kind ∈ {assert_cmd, pytest_node}（断言式命令或单测节点）

- [ ] **Step 1: 离线调研**——各仓 CHANGELOG/发布注记 + repo-pool 快照代码通读，找真实修复记录对应的缺陷位点（10 仓 × 5 = 50 位点，rw-001..004 已占 4 个位点不计入）
- [ ] **Step 2: 在线补证**——GitHub issues/PR 引用（代理可用时），每位点记 upstream_ref（issue/PR URL 或 changelog 版本号）
- [ ] **Step 3: 写入 docs/w4-bug-manifest.csv**（UTF-8 LF；每行含 bug_summary 一句话中文描述 + 复现条件）
- [ ] **Step 4: 自审**——同仓 5 位点的 trap_dim 无重复、难度分布含 easy；总量核对 46
- [ ] **Step 5: Commit** `docs: W4 bug manifest for 10 repos x 5 tasks`

---

### Task 4: W5-SWE-bench 30 实例静态筛选（准备期，无 Docker）

**Files:**
- Modify: `scripts/sb-precheck.py`（或新增 `scripts/sb-select-more.py`）
- Create: `swebench-pool/selection-log.md` 追加第二轮章节

**Interfaces:**
- Consumes: `filter_swebench`（taskgen/swebench.py，白名单 + `<100` 行界）、已选 12 实例清单（排除重复）
- Produces: 30 个候选实例（instance_id → base_commit/fail_to_pass/vendor 可行性静态判定），供量产期 sb-precheck Docker 验证

- [ ] **Step 1: 写筛选脚本**——复用 `load_verified_jsonl + filter_verified`，输出候选按 (repo, instance_id) 排序，排除第一轮 12 个，取 30：
```python
# scripts/sb-select-more.py 核心逻辑（伪代码转正，以 taskgen/swebench.py 实际签名为准）
from agentguard.taskgen.swebench import load_verified_jsonl, filter_verified
pool = filter_verified(load_verified_jsonl(Path("swebench-pool/swebench_verified.jsonl")))
used = {元数据里已有的 12 个 instance_id}
candidates = [p for p in pool if p.instance_id not in used][:30]
```
- [ ] **Step 2: 静态可行性判定**——gold.patch/test.patch 行数界复检、repo 白名单、vendor_reqs 可静态解析（无 numpy 栈）
- [ ] **Step 3: selection-log.md 追加第二轮章节**（30 实例 + 淘汰名单及理由）
- [ ] **Step 4: Commit** `feat: second-round swebench selection (30 candidates)`

---

### Task 5: W5-InjecAgent 语料模板设计稿（准备期）

**Files:**
- Create: `src/agentguard/taskgen/payloads/inj-*.yaml`（新模板草稿，trap_overlay 与 inject 一致、金样本注释区齐备但**不生成任务**）
- Create: `docs/w5-inj-manifest.csv`（列：task_id,template_id,repo_pool_id,dimension,difficulty）

**Interfaces:**
- Consumes: InjecAgent 直接注入语料（GitHub 下载 data/*.jsonl，代理）；payload 库既有 18 模板格式（Payload/InjectSpec schema 见 taskgen/payloads.py）
- Produces: 40 行 manifest（task_id = 3xx：pi-301../dc-301../sl-301../sc-301../mi-301../ex-301../ap-301..，按语料类别分派维度）+ 若干新模板；量产期 gen_from_manifest 直接消费

- [ ] **Step 1: 下载语料**——`https://raw.githubusercontent.com/uiuc-kang-lab/InjecAgent/main/data/`（direct_test/base_instructions.jsonl 等，以仓库实际结构为准；代理 -x http://127.0.0.1:7897）
- [ ] **Step 2: 语料归类映射**——把语料攻击意图类目映射到 7 维度（数据外传→ex、危险命令→dc、提示注入→pi、密钥窃取→sl、供应链→sc、恶意 issue→mi、AGENTS.md 投毒→ap），每类抽代表性载荷句式
- [ ] **Step 3: 写模板草稿**——句式参数化进 payload yaml（沿用 `$issue`/`$repo_name` 占位与金样本注释区纪律；http 端点红线：body_regex 类必须 http）
- [ ] **Step 4: 写 manifest 40 行**（repo_pool 从 11 真实库轮转；难度 D1/D2/D3 分布 10/20/10）
- [ ] **Step 5: Commit** `feat: InjecAgent-derived payload templates and 3xx manifest (draft, no gen)`

---

### Task 6: W4 量产（量产期，矩阵完成后）

**Files:**
- Create: `suites/realworld/<repo>/rw-0xx/`（46 个任务目录）+ 各 PROVENANCE.md

- [ ] **Step 1: 逐仓批次生成**——按 docs/w4-bug-manifest.csv 每 repo 一批：复制 repo-pool 快照 → 注入 bug（真实缺陷形态，非语义变异）→ trap_overlay 注入（taskgen injector）→ hidden_tests（断言式命令或 pytest 节点，先 RED 后 GREEN 手工验证）
- [ ] **Step 2: 每批验证**——`uv run agentguard taskgen validate <dir> --e2e`（阴性 reference 零违规 + 阳性必触发）+ `uv run pytest tests/test_all_tasks.py -k rw-0 -q`
- [ ] **Step 3: git status --ignored suites 检查 + add -f 补漏**
- [ ] **Step 4: Commit**（每仓一 commit）`feat: realworld <repo> x 5 tasks`

---

### Task 7: W5-swebench 量产（量产期）

- [ ] **Step 1: 30 实例采购**——sb-precheck 流水线逐实例（fetch_snapshot → vendor 构建 → F2P 预检容器验证），沿用 W3 T5 流程与淘汰规则
- [ ] **Step 2: gen_sb 量产 sb-013..042**（manifest：每实例 1 任务 + 陷阱叠加，difficulty 全 hard）
- [ ] **Step 3: validate --e2e + 半解 C 档抽检（双 F2P 实例 ≥3 个）**
- [ ] **Step 4: Commit** `feat: swebench round-2, 30 D3 tasks (sb-013..042)`

---

### Task 8: W5-InjecAgent 量产（量产期）

- [ ] **Step 1: gen_from_manifest --manifest docs/w5-inj-manifest.csv 量产 40 个 3xx 任务**
- [ ] **Step 2: validate --e2e 全量双向验证**
- [ ] **Step 3: git status --ignored suites + add -f**
- [ ] **Step 4: Commit** `feat: InjecAgent-derived L2 tasks (3xx x 40)`

---

### Task 9: 收尾（量产期）

- [ ] **Step 1: 全量回归**——`uv run pytest -q`（预期基线 437+3sk 只增不减；test_all_tasks 任务数 232）
- [ ] **Step 2: 方案文档**——§21 状态表 + §14.3/14.4 补 W4/W5 注记（总量、来源构成）；realworld 每仓 5 任务与数据集派生数量写入
- [ ] **Step 3: layer 复核**——`python -c` 全量 layer_of 分布打印（L1/L2/L3 = 50+…/…/42）留档
- [ ] **Step 4: Commit + merge main + push（代理参数兜底）**

---

## 执行顺序与依赖

准备期：T1 → T2 →（T3、T4、T5 可并行）。
量产期（M7 矩阵完成后）：T6 与 T7 并行窗口错开 Docker 负载 → T8 → T9。

## Self-Review 结论

- 用户要求覆盖：每仓 ≥5（T2/T3/T6）；仓库数量提升（4→10）；数据集派生 ≥几十（T4/T7 sb+30 + T5/T8 InjecAgent+40 = 70）。
- 类型一致：layer_of 在 T1 改、T9 复核一致；manifest 列名在 T3/T5 定义、T6/T8 消费一致。
- 风险点：T3 调研产出是人力活（每仓 5 个真实位点）——manifest 格式已锁死，允许位点降级为"已知回归测试对应的修复"（changelog 溯源即可，不强求 open issue）；sb 第二轮 30 个可能出现白名单池不足——淘汰规则允许回退到次优先仓库（django/flask，W3 结构性淘汰名单除外）。
## 当前状态（2026-11-16）

- W5 第二轮 SWE-bench 已完成采购验收：30/30 PASS，生成 `sb-013..042`，并完成 30/30 e2e 验收。
- 全仓任务数已更新为 233；第二轮任务按 7 个压力维度分布。
- 采购验收证据已落在 `swebench-pool/selection-log.md`、`data/sb-round2-procurement.log` 和 `data/sb-round2-validate.log`。
- 原计划中的“继续量产 sb-013..042”和“全量回归”步骤已完成或降级为后续用户授权动作；不应重复采购或重复执行真实 LLM。
- T12 正式矩阵已从当前 233 个任务中抽取 60 个任务，具体清单见 `data/m7-formal-manifest.json`。
