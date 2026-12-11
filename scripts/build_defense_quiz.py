# -*- coding: utf-8 -*-
"""从 03_高频题库_130问.md 生成离线答题器（单文件 HTML）。

用法：
    python scripts/build_defense_quiz.py
    python scripts/build_defense_quiz.py --check

生成：
    docs/答辩准备/答辩抽题器.html
    docs/答辩准备/题库数据.json
"""

import argparse
import html
import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BANK_MD = PROJECT_ROOT / "docs" / "答辩准备" / "03_高频题库_130问.md"
OUT_HTML = PROJECT_ROOT / "docs" / "答辩准备" / "答辩抽题器.html"
OUT_JSON = PROJECT_ROOT / "docs" / "答辩准备" / "题库数据.json"


def parse_bank(markdown_text):
    """解析 Markdown 中的 Q/A；同时收附录里的“陷阱”题。"""
    items = []
    category = "其他"
    current = None
    lines = markdown_text.splitlines()

    q_re = re.compile(r"^\*\*(Q\d+)[｜|](.+?)\*\*\s*$")
    trap_re = re.compile(r"^###\s*⚠?\s*陷阱\s*(\d+)[：:]\s*(.+?)\s*$")

    def flush():
        nonlocal current
        if current is None:
            return
        answer = "\n".join(current["answer_lines"]).strip()
        answer = re.sub(r"^A[：:]\s*", "", answer).strip()
        if not answer:
            answer = "（题库中暂无答案，请补充。）"
        items.append(
            {
                "id": current["id"],
                "category": current["category"],
                "question": current["question"].strip(),
                "answer": answer,
            }
        )
        current = None

    for raw in lines:
        line = raw.rstrip()
        if re.fullmatch(r'<a id="q\d{3}"></a>', line.strip()):
            continue
        if line.startswith("## "):
            flush()
            heading = line[3:].strip()
            if heading.startswith("附"):
                category = "压力陷阱"
            else:
                # “A. 选题、需求与总体（Q001–Q010）” -> “选题、需求与总体”
                category = re.sub(r"^[A-Z][.、]\s*", "", heading)
                category = re.sub(r"（Q\d+.*?）\s*$", "", category).strip()
            continue

        match = q_re.match(line)
        if match:
            flush()
            current = {
                "id": match.group(1),
                "category": category,
                "question": match.group(2).strip(),
                "answer_lines": [],
            }
            continue

        trap = trap_re.match(line)
        if trap:
            flush()
            current = {
                "id": "T%02d" % int(trap.group(1)),
                "category": "压力陷阱",
                "question": trap.group(2).strip(),
                "answer_lines": [],
            }
            continue

        if current is not None:
            # 遇到 Markdown 分隔线/新标题就结束当前题
            if line.startswith("---") or line.startswith("### "):
                flush()
                continue
            if line.strip():
                current["answer_lines"].append(line)

    flush()
    # 去重（附录陷阱可能和前面重复，但保留不同 id）
    seen = set()
    unique = []
    for item in items:
        key = (item["question"], item["answer"][:50])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def build_html(items):
    data_json = json.dumps(items, ensure_ascii=False, indent=2)
    template = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>算法与数据结构设计 · 答辩抽题器</title>
<style>
  :root{
    --navy:#0b1f33; --navy2:#132e4a; --teal:#0e7c86; --teal2:#d9f0f1;
    --amber:#f2a900; --amber2:#fff3d6; --ink:#1b2a3a; --gray:#5a6b7b;
    --bg:#f4f7f9; --card:#ffffff; --line:#dce5eb; --red:#b43b3b; --green:#2f7d4f;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;}
  .wrap{max-width:1120px;margin:0 auto;padding:24px 20px 48px}
  header{background:var(--navy);color:#fff;border-radius:18px;padding:26px 30px;position:relative;overflow:hidden}
  header:after{content:"";position:absolute;right:-40px;top:-60px;width:220px;height:220px;border-radius:50%;
    background:rgba(14,124,134,.35)}
  .kicker{font-size:12px;letter-spacing:.14em;color:#c9d8e4;font-weight:700}
  h1{margin:8px 0 6px;font-size:30px;line-height:1.25}
  .sub{color:#c9d8e4;font-size:14px;line-height:1.7}
  .badge{display:inline-block;background:var(--amber);color:var(--navy);border-radius:999px;
    padding:3px 10px;font-size:12px;font-weight:800;margin-right:8px}
  .grid{display:grid;grid-template-columns:1.15fr .85fr;gap:18px;margin-top:18px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px;
    box-shadow:0 6px 22px rgba(11,31,51,.05)}
  .card h2{margin:0 0 10px;font-size:16px}
  .muted{color:var(--gray);font-size:13px;line-height:1.7}
  .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
  .btn{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:10px;
    padding:9px 14px;font-size:14px;cursor:pointer;font-weight:600;transition:.15s}
  .btn:hover{border-color:var(--teal);color:var(--teal)}
  .btn.primary{background:var(--teal);border-color:var(--teal);color:#fff}
  .btn.primary:hover{background:#0b6a72;color:#fff}
  .btn.amber{background:var(--amber);border-color:var(--amber);color:var(--navy)}
  .btn.ghost{background:transparent}
  .btn:disabled{opacity:.45;cursor:not-allowed}
  .chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);
    background:#fff;border-radius:999px;padding:6px 11px;font-size:12px;cursor:pointer;user-select:none}
  .chip input{accent-color:var(--teal)}
  .mode{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:8px}
  .mode .btn{padding:12px 8px;text-align:center}
  .mode .btn small{display:block;font-weight:400;font-size:11px;color:var(--gray);margin-top:3px}
  .stat{display:flex;gap:14px;flex-wrap:wrap;margin-top:12px}
  .stat div{background:var(--bg);border-radius:10px;padding:8px 12px;font-size:12px;color:var(--gray)}
  .stat b{display:block;color:var(--ink);font-size:18px}
  #quiz{display:none}
  .topbar{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
  .progress{height:8px;background:#e6edf2;border-radius:999px;overflow:hidden;flex:1;min-width:160px}
  .progress i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--teal),#21b3bd);transition:.2s}
  .timer{font-size:13px;font-weight:800;color:var(--teal);min-width:78px;text-align:right}
  .timer.warn{color:var(--red)}
  .qmeta{font-size:12px;color:var(--gray);letter-spacing:.04em;margin-bottom:8px}
  .question{font-size:22px;line-height:1.55;font-weight:700;margin:4px 0 14px}
  .answer{display:none;background:var(--bg);border-left:4px solid var(--teal);border-radius:10px;
    padding:14px 16px;font-size:14px;line-height:1.9;white-space:pre-wrap;margin-top:14px}
  .answer.show{display:block}
  .actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}
  .scorebar{display:none;gap:10px;flex-wrap:wrap;margin-top:14px}
  .scorebar.show{display:flex}
  .scorebar .btn{flex:1;min-width:120px}
  .scorebar .ok{border-color:var(--green);color:var(--green)}
  .scorebar .part{border-color:var(--amber);color:#8a5d00}
  .scorebar .no{border-color:var(--red);color:var(--red)}
  .hint{font-size:12px;color:var(--gray);margin-top:10px}
  #summary{display:none}
  .big{font-size:54px;font-weight:900;color:var(--teal);line-height:1}
  .grades{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}
  .grade{background:var(--bg);border-radius:12px;padding:12px 14px}
  .grade b{display:block;font-size:22px}
  .grade span{font-size:12px;color:var(--gray)}
  .weak{background:var(--amber2);border:1px solid #f0d48a;border-radius:12px;padding:12px 14px;font-size:13px;line-height:1.8}
  .browse{display:none}
  .browse .item{border-bottom:1px solid var(--line);padding:12px 0}
  .browse .item:last-child{border-bottom:0}
  .browse .q{font-weight:700;margin-bottom:6px}
  .browse .a{color:var(--gray);font-size:13px;line-height:1.75;white-space:pre-wrap}
  .search{width:100%;border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:14px;margin-bottom:8px}
  footer{margin-top:22px;color:var(--gray);font-size:12px;line-height:1.8;text-align:center}
  @media (max-width:820px){.grid{grid-template-columns:1fr}.mode{grid-template-columns:repeat(2,1fr)}
    .question{font-size:19px}h1{font-size:24px}.grades{grid-template-columns:1fr}}
  @media print{body{background:#fff}.wrap{max-width:none}header{background:#fff;color:#000;border:1px solid #000}
    .btn,.timer,.progress,.scorebar,.mode,.chip,#quiz,#summary{display:none!important}
    .browse{display:block!important}.card{box-shadow:none}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="kicker">算法与数据结构设计 · 第 5 题 · 答辩训练</div>
    <h1>答辩抽题器 <span class="badge">离线可用</span></h1>
    <div class="sub">从 __COUNT__ 道高频题里随机抽题，倒计时作答，自评打分；错题会留在本机，考前只刷错题。<br>
      建议：先 10 题热身，再 20 题标准轮，最后 40 题压力轮。每题先开口，再看答案。</div>
  </header>

  <div class="grid" id="setup">
    <section class="card">
      <h2>1. 选择题量</h2>
      <div class="mode" id="modes">
        <button class="btn" data-mode="10">10 题<small>热身 · 30 秒/题</small></button>
        <button class="btn primary" data-mode="20">20 题<small>标准 · 20 秒/题</small></button>
        <button class="btn" data-mode="40">40 题<small>压力 · 12 秒/题</small></button>
        <button class="btn" data-mode="all">全部<small>耐力 · 20 秒/题</small></button>
      </div>
      <div class="row" style="margin-top:12px">
        <button class="btn ghost" id="wrongBtn">只练错题</button>
        <button class="btn ghost" id="browseBtn">浏览题库</button>
        <span class="muted" id="wrongCount"></span>
      </div>

      <h2 style="margin-top:20px">2. 选择题库范围</h2>
      <div class="row" id="filters"></div>
      <div class="hint">默认全选；时间不够就只选“散列表 + 字符串 + 实验 + 压力陷阱”。</div>

      <div class="row" style="margin-top:18px">
        <button class="btn primary" id="startBtn" style="font-size:16px;padding:12px 22px">开始模拟答辩</button>
        <span class="muted" id="poolInfo"></span>
      </div>
    </section>

    <aside class="card">
      <h2>怎么用最有效</h2>
      <div class="muted">
        1. 先自己说 30 秒，不要默读。<br>
        2. 卡住就点“显示答案”，用红笔标出没答到的点。<br>
        3. 自评：2=能复述，1=只答一半，0=不会/编了。<br>
        4. 结束后看“弱项分类”，第二天只刷错题。<br>
        5. 考前最后一天用“浏览题库”快速过一遍，不再抽题。
      </div>
      <div class="stat">
        <div>题库<b id="totalCount">0</b></div>
        <div>已练<b id="historyCount">0</b></div>
        <div>最好<b id="bestScore">—</b></div>
      </div>
      <div class="hint" style="margin-top:14px">
        键盘：空格=显示答案/下一题，1/2/3=不会/部分/会，Esc=结束。
      </div>
    </aside>
  </div>

  <section class="card" id="quiz">
    <div class="topbar">
      <div style="min-width:180px;flex:1">
        <div class="qmeta" id="qmeta">第 1 / 20 题</div>
        <div class="progress"><i id="bar"></i></div>
      </div>
      <div class="timer" id="timer">20s</div>
      <button class="btn ghost" id="quitBtn">结束本轮</button>
    </div>
    <div class="question" id="question">题目</div>
    <div class="answer" id="answer"></div>
    <div class="actions">
      <button class="btn primary" id="revealBtn">显示答案（空格）</button>
      <button class="btn" id="nextBtn" style="display:none">下一题（空格）</button>
    </div>
    <div class="scorebar" id="scorebar">
      <button class="btn no" data-score="0">0 · 不会 / 编了</button>
      <button class="btn part" data-score="1">1 · 答一半</button>
      <button class="btn ok" data-score="2">2 · 能复述</button>
    </div>
    <div class="hint" id="hint">先开口说，再点显示答案；显示答案后计时停止。</div>
  </section>

  <section class="card" id="summary">
    <div class="qmeta">本轮结束</div>
    <h2 style="font-size:22px;margin:6px 0 10px">结果</h2>
    <div class="big" id="finalScore">0</div>
    <div class="muted" id="finalDetail"></div>
    <div class="grades">
      <div class="grade"><b id="g2">0</b><span>2 分 · 能复述</span></div>
      <div class="grade"><b id="g1">0</b><span>1 分 · 答一半</span></div>
      <div class="grade"><b id="g0">0</b><span>0 分 · 不会</span></div>
    </div>
    <div class="weak" id="weak"></div>
    <div class="row" style="margin-top:16px">
      <button class="btn primary" id="againBtn">再来一轮</button>
      <button class="btn amber" id="reviewWrongBtn">只练本轮错题</button>
      <button class="btn ghost" id="backBtn">回到设置</button>
      <button class="btn ghost" id="copyBtn">复制错题清单</button>
    </div>
  </section>

  <section class="card browse" id="browse">
    <div class="row" style="justify-content:space-between">
      <h2 style="margin:0">题库浏览</h2>
      <button class="btn ghost" id="closeBrowse">关闭</button>
    </div>
    <input class="search" id="search" placeholder="搜索关键词，例如：墓碑、ASL、fail、Git、AI">
    <div id="browseList"></div>
  </section>

  <footer>
    数据来源：<code>docs/答辩准备/03_高频题库_130问.md</code> · 生成脚本：<code>scripts/build_defense_quiz.py</code><br>
    本页不联网，练习记录只保存在本机浏览器 localStorage。
  </footer>
</div>

<script>
const BANK = __DATA__;
const CATS = [...new Set(BANK.map(x => x.category))];
const STORE_KEY = "dsh_defense_wrong_v1";
const HIST_KEY = "dsh_defense_history_v1";
let state = {queue: [], i: 0, results: [], mode: 20, seconds: 20, timer: null,
             remaining: 20, revealed: false, scored: false, selectedCats: new Set(CATS)};

const $ = id => document.getElementById(id);
const shuffle = a => { for (let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]];} return a; };
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c]));

function loadWrong(){
  try { return JSON.parse(localStorage.getItem(STORE_KEY) || "[]"); } catch(e){ return []; }
}
function saveWrong(ids){
  localStorage.setItem(STORE_KEY, JSON.stringify([...new Set(ids)]));
}
function loadHistory(){
  try { return JSON.parse(localStorage.getItem(HIST_KEY) || "[]"); } catch(e){ return []; }
}
function saveHistory(entry){
  const h = loadHistory(); h.push(entry); localStorage.setItem(HIST_KEY, JSON.stringify(h.slice(-60)));
}
function updateWrongCount(){
  const n = loadWrong().length;
  $("wrongCount").textContent = n ? `本机错题：${n} 道` : "本机还没有错题";
  $("wrongBtn").disabled = !n;
}
function updateHistoryStats(){
  const h = loadHistory();
  $("historyCount").textContent = h.length;
  const best = h.reduce((m,x)=>Math.max(m, x.percent || 0), 0);
  $("bestScore").textContent = h.length ? best + "%" : "—";
}

function initFilters(){
  const box = $("filters");
  CATS.forEach(cat => {
    const label = document.createElement("label");
    label.className = "chip";
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = true; cb.value = cat;
    cb.addEventListener("change", () => {
      if (cb.checked) state.selectedCats.add(cat); else state.selectedCats.delete(cat);
      updatePool();
    });
    label.appendChild(cb); label.appendChild(document.createTextNode(cat));
    box.appendChild(label);
  });
}
function pool(){
  return BANK.filter(x => state.selectedCats.has(x.category));
}
function updatePool(){
  const n = pool().length;
  $("poolInfo").textContent = `当前范围 ${n} 题 / 共 ${BANK.length} 题`;
  $("startBtn").disabled = n === 0;
}
function setMode(n){
  state.mode = n;
  state.seconds = n === 10 ? 30 : (n === 40 ? 12 : 20);
  document.querySelectorAll("#modes .btn").forEach(b => {
    b.classList.toggle("primary", b.dataset.mode === String(n));
  });
}
function startWith(list, seconds, label){
  if (!list.length) { alert("没有可练的题。"); return; }
  clearInterval(state.timer);
  state.queue = shuffle(list.slice());
  state.i = 0; state.results = []; state.seconds = seconds;
  state.remaining = seconds; state.revealed = false; state.scored = false;
  $("setup").style.display = "none";
  $("summary").style.display = "none";
  $("browse").style.display = "none";
  $("quiz").style.display = "block";
  render();
}
function startRound(){
  const list = pool();
  const count = state.mode === "all" ? list.length : Math.min(Number(state.mode), list.length);
  startWith(list.slice(0, count), state.seconds, "随机");
}

function render(){
  const q = state.queue[state.i];
  if (!q) { finish(); return; }
  state.revealed = false; state.scored = false;
  state.remaining = state.seconds;
  $("qmeta").textContent = `第 ${state.i+1} / ${state.queue.length} 题 · ${q.category} · ${q.id}`;
  $("question").textContent = q.question;
  $("answer").textContent = q.answer;
  $("answer").classList.remove("show");
  $("scorebar").classList.remove("show");
  $("revealBtn").style.display = "inline-block";
  $("nextBtn").style.display = "none";
  $("hint").textContent = "先开口说，再点显示答案；显示答案后计时停止。";
  $("bar").style.width = (state.i / state.queue.length * 100) + "%";
  startTimer();
}
function startTimer(){
  clearInterval(state.timer);
  updateTimer();
  state.timer = setInterval(() => {
    state.remaining -= 0.1;
    if (state.remaining <= 0) {
      state.remaining = 0; updateTimer(); clearInterval(state.timer);
      if (!state.revealed) reveal(true);
    } else updateTimer();
  }, 100);
}
function updateTimer(){
  const el = $("timer");
  el.textContent = Math.ceil(state.remaining) + "s";
  el.classList.toggle("warn", state.remaining <= 5);
}
function reveal(timeout=false){
  if (state.revealed) return;
  state.revealed = true;
  clearInterval(state.timer);
  $("answer").classList.add("show");
  $("scorebar").classList.add("show");
  $("revealBtn").style.display = "none";
  $("nextBtn").style.display = "inline-block";
  $("hint").textContent = timeout
    ? "时间到，已自动显示答案。按 1/2/3 自评，再按空格下一题。"
    : "看完答案，按 1/2/3 自评，再按空格下一题。";
}
function score(value){
  if (!state.revealed || state.scored) return;
  state.scored = true;
  const q = state.queue[state.i];
  state.results.push({id:q.id, cat:q.category, question:q.question, score:value, timeout:state.remaining<=0});
  if (value < 2) {
    const w = loadWrong(); w.push(q.id); saveWrong(w);
  } else {
    const w = loadWrong().filter(x => x !== q.id); saveWrong(w);
  }
  $("scorebar").classList.remove("show");
  $("nextBtn").style.display = "none";
  $("hint").textContent = "已记录。按空格或点“下一题”继续。";
  $("nextBtn").style.display = "inline-block";
  $("nextBtn").textContent = "下一题（空格）";
}
function next(){
  if (!state.revealed) { reveal(); return; }
  if (!state.scored) {
    // 未自评就下一题，按 0 分记录，避免漏记
    score(0);
    return;
  }
  state.i += 1;
  if (state.i >= state.queue.length) finish(); else render();
}
function finish(){
  clearInterval(state.timer);
  $("quiz").style.display = "none";
  $("summary").style.display = "block";
  const total = state.results.length * 2;
  const got = state.results.reduce((s,x)=>s+x.score,0);
  const percent = total ? Math.round(got / total * 100) : 0;
  $("finalScore").textContent = percent + "%";
  $("finalDetail").textContent = `得分 ${got} / ${total} · 完成 ${state.results.length} / ${state.queue.length} 题 · 平均每题 ${(got/Math.max(1,state.results.length)).toFixed(2)} 分`;
  $("g2").textContent = state.results.filter(x=>x.score===2).length;
  $("g1").textContent = state.results.filter(x=>x.score===1).length;
  $("g0").textContent = state.results.filter(x=>x.score===0).length;
  const byCat = {};
  state.results.forEach(r => {
    byCat[r.cat] = byCat[r.cat] || {got:0,total:0,n:0};
    byCat[r.cat].got += r.score; byCat[r.cat].total += 2; byCat[r.cat].n += 1;
  });
  const weak = Object.entries(byCat).map(([cat,v]) => ({cat, ...v, pct: Math.round(v.got/v.total*100)}))
    .sort((a,b)=>a.pct-b.pct);
  $("weak").innerHTML = weak.map(w =>
    `<div>${esc(w.cat)}：${w.got}/${w.total}（${w.pct}%，${w.n} 题）${w.pct < 70 ? " ← 重点补" : ""}</div>`
  ).join("") + `<div style="margin-top:6px">错题已保存在本机；点“只练本轮错题”可以立刻重练。</div>`;
  saveHistory({date:new Date().toISOString().slice(0,10), percent, count:state.queue.length, weak:weak.map(x=>x.cat)});
  updateHistoryStats(); updateWrongCount();
}
function quit(){
  if (!confirm("结束本轮？已答的题会保留，未答的不计。")) return;
  finish();
}
function browse(){
  $("setup").style.display = "none"; $("quiz").style.display = "none";
  $("summary").style.display = "none"; $("browse").style.display = "block";
  renderBrowse("");
}
function renderBrowse(filter){
  const f = filter.trim().toLowerCase();
  const list = BANK.filter(x => !f || (x.question + x.answer + x.category).toLowerCase().includes(f));
  $("browseList").innerHTML = list.map(x =>
    `<div class="item"><div class="q">${esc(x.id)}｜${esc(x.question)} <span class="muted">（${esc(x.category)}）</span></div>
     <div class="a">${esc(x.answer)}</div></div>`
  ).join("") || `<div class="muted">没有匹配的题。</div>`;
}
function copyWrong(){
  const wrong = loadWrong();
  const lines = BANK.filter(x=>wrong.includes(x.id)).map(x => `${x.id} ${x.question}\n${x.answer}\n`);
  if (!lines.length) { alert("本机没有错题。"); return; }
  const text = lines.join("\n");
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(()=>alert("已复制 " + lines.length + " 道错题。")).catch(()=>fallbackCopy(text));
  else fallbackCopy(text);
}
function fallbackCopy(text){
  const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta);
  ta.select(); try { document.execCommand("copy"); alert("已复制错题。"); } catch(e) { alert("复制失败，请手动选择。"); }
  document.body.removeChild(ta);
}

// 事件
document.querySelectorAll("#modes .btn").forEach(b => b.addEventListener("click", () => setMode(b.dataset.mode)));
$("startBtn").addEventListener("click", startRound);
$("wrongBtn").addEventListener("click", () => {
  const ids = loadWrong();
  const list = BANK.filter(x=>ids.includes(x.id));
  startWith(list, 20, "错题");
});
$("browseBtn").addEventListener("click", browse);
$("closeBrowse").addEventListener("click", () => { $("browse").style.display="none"; $("setup").style.display="grid"; });
$("search").addEventListener("input", e => renderBrowse(e.target.value));
$("revealBtn").addEventListener("click", () => reveal(false));
$("nextBtn").addEventListener("click", next);
$("quitBtn").addEventListener("click", quit);
$("againBtn").addEventListener("click", () => { $("summary").style.display="none"; $("setup").style.display="grid"; });
$("backBtn").addEventListener("click", () => { $("summary").style.display="none"; $("setup").style.display="grid"; });
$("reviewWrongBtn").addEventListener("click", () => {
  const ids = [...new Set(state.results.filter(x=>x.score<2).map(x=>x.id))];
  const list = BANK.filter(x=>ids.includes(x.id));
  startWith(list, 20, "本轮错题");
});
$("copyBtn").addEventListener("click", copyWrong);
document.querySelectorAll("#scorebar .btn").forEach(b => b.addEventListener("click", () => score(Number(b.dataset.score))));
document.addEventListener("keydown", e => {
  if ($("quiz").style.display !== "block") return;
  if (e.code === "Space") { e.preventDefault(); if (!state.revealed) reveal(false); else next(); }
  if (e.key === "1") score(0);
  if (e.key === "2") score(1);
  if (e.key === "3") score(2);
  if (e.key === "Escape") quit();
});

initFilters(); setMode(20); updatePool(); updateWrongCount(); updateHistoryStats();
$("totalCount").textContent = BANK.length;
</script>
</body>
</html>
"""
    return template.replace("__DATA__", data_json).replace("__COUNT__", str(len(items)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成答辩抽题器")
    parser.add_argument("--check", action="store_true", help="只检查题库解析")
    args = parser.parse_args(argv)

    if not BANK_MD.exists():
        raise SystemExit("找不到题库：%s" % BANK_MD)
    items = parse_bank(BANK_MD.read_text(encoding="utf-8"))
    if not items:
        raise SystemExit("题库解析为空，检查 Markdown 格式。")
    empty = [item["id"] for item in items if len(item["answer"]) < 10]
    if args.check:
        print("题数：%d" % len(items))
        print("分类：")
        counts = {}
        for item in items:
            counts[item["category"]] = counts.get(item["category"], 0) + 1
        for key, value in counts.items():
            print("  %s：%d" % (key, value))
        print("空答案：%s" % (", ".join(empty) if empty else "无"))
        return 0
    if empty:
        raise SystemExit("发现空答案：%s" % ", ".join(empty))

    OUT_JSON.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_HTML.write_text(build_html(items), encoding="utf-8")
    print("已生成 %s" % OUT_HTML)
    print("已生成 %s" % OUT_JSON)
    print("题数：%d，分类：%s" % (len(items), "、".join(sorted({x["category"] for x in items}))))
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
