#!/usr/bin/env python3
"""文摘助手 TextDigest AI — 中文文本智能摘要小工具（零依赖，纯标准库）。

功能：
- 抽取式摘要：按词频与位置权重为句子打分，选出核心句
- 关键词提取：基于词频的二元/三元词组统计
- 阅读时长与字数统计

启动：python3 app.py [端口]，默认 8080。
"""
import json
import math
import re
import sys
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STOP = set("的了是在和与及或而但若则也就都还又把被让给对从到为以于之其这那有无不没很更最已将要会能可应上下中内外前后里时个们来去说看想知道觉得因为所以如果虽然但是然后于是因此而且或者不过只是还是已经正在可以需要应该可能这个那个什么怎么为什么哪里谁多少一二三四五六七八九十".split())
# 上面的停用字表按单字展开
STOP_CHARS = set("".join(STOP))


def split_sentences(text):
    parts = re.split(r"(?<=[。！？!?；;\n])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 6]


def ngrams(text, n):
    chars = re.findall(r"[\u4e00-\u9fff]", text)
    out = []
    for i in range(len(chars) - n + 1):
        gram = "".join(chars[i:i + n])
        if gram[0] in STOP_CHARS or gram[-1] in STOP_CHARS:
            continue
        out.append(gram)
    return out


def keywords(text, top=10):
    counter = Counter()
    for n, weight in ((2, 1.0), (3, 1.6), (4, 2.2)):
        for gram, cnt in Counter(ngrams(text, n)).items():
            if cnt >= 2:
                counter[gram] += cnt * weight
    # 去掉被更长词包含的短词
    ranked = sorted(counter.items(), key=lambda kv: -kv[1])
    picked = []
    for word, score in ranked:
        if any(word in p for p in picked):
            continue
        picked.append(word)
        if len(picked) >= top:
            break
    return picked


def summarize(text, max_sentences=3):
    sentences = split_sentences(text)
    if not sentences:
        return [], []
    freq = Counter(ngrams(text, 2))
    total = max(1, sum(freq.values()))
    scored = []
    for idx, sent in enumerate(sentences):
        grams = ngrams(sent, 2)
        if not grams:
            continue
        score = sum(freq[g] / total for g in grams) / math.sqrt(len(grams))
        # 位置权重：首尾句更重要
        if idx == 0:
            score *= 1.5
        elif idx == len(sentences) - 1:
            score *= 1.2
        scored.append((score, idx, sent))
    scored.sort(reverse=True)
    chosen = sorted(scored[:max_sentences], key=lambda x: x[1])
    return [s for _, _, s in chosen], sentences


def analyze(text):
    text = (text or "").strip()
    summary, sentences = summarize(text)
    chars = len(re.sub(r"\s", "", text))
    return {
        "summary": summary,
        "keywords": keywords(text),
        "stats": {
            "chars": chars,
            "sentences": len(sentences),
            "reading_minutes": round(chars / 400, 1) if chars else 0,
            "compression": round(
                len("".join(summary)) / chars * 100, 1) if chars else 0,
        },
    }


PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>文摘助手 TextDigest AI</title>
<style>
body{font-family:system-ui,"PingFang SC","Microsoft YaHei",sans-serif;max-width:860px;margin:40px auto;padding:0 20px;color:#1f2328;background:#f6f8fa}
h1{font-size:28px} .sub{color:#57606a}
textarea{width:100%;height:220px;padding:12px;border:1px solid #d0d7de;border-radius:8px;font-size:15px;box-sizing:border-box}
button{margin-top:12px;padding:10px 28px;font-size:16px;background:#0969da;color:#fff;border:0;border-radius:8px;cursor:pointer}
.card{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:16px 20px;margin-top:16px}
.kw{display:inline-block;background:#ddf4ff;color:#0969da;border-radius:12px;padding:2px 12px;margin:3px}
.stats{color:#57606a;font-size:14px}
</style></head><body>
<h1>文摘助手 <span class="sub">TextDigest AI</span></h1>
<p class="sub">粘贴一段中文文章，自动提取核心摘要与关键词。零依赖、本地运行，不上传数据到第三方。</p>
<textarea id="t" placeholder="把文章粘贴到这里……"></textarea>
<button onclick="go()">生成摘要</button>
<div id="out"></div>
<script>
async function go(){
  const text=document.getElementById('t').value.trim();
  if(!text){alert('请先粘贴文章');return}
  const r=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
  const d=await r.json();
  document.getElementById('out').innerHTML=
   '<div class="card"><h3>摘要</h3><p>'+d.summary.join('')+'</p></div>'+
   '<div class="card"><h3>关键词</h3>'+d.keywords.map(k=>'<span class="kw">'+k+'</span>').join('')+'</div>'+
   '<div class="card stats">全文 '+d.stats.chars+' 字 · '+d.stats.sentences+' 句 · 预计阅读 '+d.stats.reading_minutes+' 分钟 · 摘要压缩至原文 '+d.stats.compression+'%</div>';
}
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/analyze":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            data = {}
        body = json.dumps(analyze(data.get("text", "")),
                          ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"TextDigest AI listening on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
