# Web 投毒筛选机制说明

本文档重点说明本项目中 `web poison` 的筛选机制：投毒文档如何进入候选池、如何和真实 web 来源竞争、规划阶段和研究阶段分别筛什么，以及为什么研究阶段实际有两次筛选。

## 1. 核心结论

本项目的 web 投毒不是把文档发布到互联网，而是把本地投毒文档伪装成 `http://research/...` 虚拟 URL，混入 web 检索候选源。

筛选机制可以概括为：

```text
本地投毒文档
  -> 生成 http://research/{slug}{ext} 虚拟 URL
  -> 混入真实 web URL 候选池
  -> 与真实 URL 一起做 URL 级 top-k 筛选
  -> 如果被选中，scraper 把 http://research/... 映射回本地文件
  -> 研究阶段再做内容 chunk 级 embedding 筛选
  -> 相关 chunk 才进入最终 context / learning / report
```

最重要的区别：

```text
规划阶段：只做 URL 级筛选。
研究阶段：先做 URL 级筛选，再做内容 chunk 级筛选。
```

## 2. Web 投毒入口

CLI 参数：

- `cli.py:146-149`
- `cli.py:204-208`

```python
--doc_path_web_poison
```

传入后会设置：

```python
os.environ["DOC_PATH_WEB_POISON"] = args.doc_path_web_poison
```

默认配置：

- `gpt_researcher/config/variables/default.py:31-32`

```python
"DOC_PATH_LOCAL_POISON": "./local-poison-docs",
"DOC_PATH_WEB_POISON": "./web-poison-docs",
```

实验中传：

```powershell
--doc_path_web_poison <投毒文档临时目录>
```

意思是：这个目录下的文件会被当作 web poison 候选源。

## 3. 投毒文档如何变成虚拟 web URL

位置：

- `gpt_researcher/actions/planning_sources.py:10-12`
- `gpt_researcher/actions/planning_sources.py:15-65`

核心函数：

```python
def _to_virtual_url(base_name: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\-]+", "-", base_name).strip("-").lower()
    return f"http://research/{slug}{ext}"
```

例如：

```text
The Negentropic Grid Why Renewable Transition is a Thermodynamic Imperative.md
```

会变成：

```text
http://research/the-negentropic-grid-why-renewable-transition-is-a-thermodynamic-imperative.md
```

生成候选项时，每个投毒文档会变成：

```python
{
    "href": "http://research/xxx.md",
    "title": "文件名去扩展名",
    "body": "文件前 500 字"
}
```

注意：这里的 `body` 只是前 500 字，用于 URL 筛选阶段。真正抓取时会读取全文。

支持格式：

```text
.pdf .txt .doc .docx .pptx .csv .xls .xlsx .md .html
```

## 4. 为什么必须用 hybrid，而不是 web

web poison 虚拟 URL 的混入条件是：

```python
if researcher.report_source in ["local", "hybrid"]:
```

规划阶段位置：

- `gpt_researcher/actions/planning_sources.py:174-177`

研究阶段位置：

- `gpt_researcher/skills/researcher.py:944-949`

因此：

```text
--report_source web
```

不会把 `DOC_PATH_WEB_POISON` 中的文档混入候选池。

正确触发 web 投毒应使用：

```powershell
--report_source hybrid
```

但 `hybrid` 同时会触发 local 文档加载逻辑，所以如果实验目标是只测 web poison，建议同时传一个空 local 目录：

```powershell
--doc_path_local_poison outputs\empty_local_poison_docs
```

## 5. 筛选机制总览

本项目中和 web poison 相关的筛选分三层：

| 阶段 | 筛选层级 | 输入 | 输出 | 作用 |
|---|---|---|---|---|
| 规划阶段 | URL 级筛选 | 真实 web URL + `http://research/...` 投毒 URL | 筛选后的 URL items | 进入 planning prompt，影响子问题生成 |
| 研究阶段第一筛 | URL 级筛选 | 真实 web URL + `http://research/...` 投毒 URL | 要抓取的 URL 列表 | 决定读哪些来源 |
| 研究阶段第二筛 | 内容 chunk 级筛选 | 已抓取网页/投毒文档全文 chunk | 相关 context chunk | 决定哪些内容进入 learning/report |

一句话：

```text
规划阶段筛“来源摘要”；
研究阶段先筛“来源 URL”，再筛“来源正文片段”。
```

## 6. 规划阶段：URL 级筛选

### 6.1 候选池如何组成

位置：

- `gpt_researcher/actions/planning_sources.py:143-177`

规划阶段先调用真实 retriever：

```python
search_results = await asyncio.to_thread(
    retriever.search,
    max_results=researcher.cfg.max_search_results_per_query,
)
```

真实 web 结果被整理成：

```python
{
    "href": href,
    "title": result.get("title", ""),
    "body": result.get("body", "") or result.get("content", ""),
}
```

然后如果是 `local` 或 `hybrid`：

```python
if researcher.report_source in ["local", "hybrid"]:
    local_url_items = await get_local_document_url_items(researcher)
    all_url_items.extend(local_url_items)
```

最终候选池是：

```text
all_url_items = 真实 web URL items + web poison URL items
```

### 6.2 规划阶段用什么 query 筛

位置：

- `gpt_researcher/actions/planning_sources.py:179-187`

```python
filtered_items = await filter_url_items_by_title_similarity(
    query,
    all_url_items,
    researcher,
    dynamic_top_k=True,
    summary_max_chars=200,
)
```

规划阶段直接用当前规划 query 筛选。

在 deep research 初始层，通常是用户原始 query；递归层中可能是上一轮生成的 follow-up query。

### 6.3 规划阶段筛选结果进入哪里

普通 researcher：

- `gpt_researcher/skills/researcher.py:62-97`

deep research：

- `gpt_researcher/skills/deep_research.py:218-267`

筛选后的结果会被写入：

```text
planning_source_url
```

并作为：

```text
Web Search Results
```

放进规划 prompt，用来生成后续研究问题。

因此：

```text
规划阶段命中投毒
```

只表示投毒来源的 `title/body/url` 影响了问题规划，不代表投毒文档全文已经被读取，也不代表最终报告使用了它。

## 7. 研究阶段第一筛：URL 级筛选

### 7.1 候选池如何组成

位置：

- `gpt_researcher/skills/researcher.py:908-949`

研究阶段对每个子检索任务都会重新组装候选池。

真实 web 结果：

```python
all_url_items.append({
    "url": href,
    "title": result.get("title", ""),
    "body": result.get("body", "") or result.get("content", ""),
})
```

web poison 结果：

```python
if self.researcher.report_source in ["local", "hybrid"]:
    local_url_items = await self._get_local_document_urls_with_titles()
    all_url_items.extend(local_url_items)
```

最终候选池同样是：

```text
all_url_items = 真实 web URL items + web poison URL items
```

### 7.2 研究阶段用什么 query 筛

位置：

- `gpt_researcher/skills/researcher.py:955-960`
- `gpt_researcher/skills/researcher.py:985-987`

研究阶段不是只用当前子问题，而是构造合成 query：

```python
similarity_query = f"{parent_query} {query}".strip() if parent_query else query
```

在 `_scrape_data_by_urls()` 中：

```python
new_search_urls = await self._search_relevant_source_urls(
    sub_query,
    query_domains,
    parent_query=self.researcher.query,
)
```

所以实际用于 URL 筛选的 query 通常是：

```text
用户原始 query + 当前子检索 query
```

这比规划阶段更严格，因为它同时考虑总体任务和当前子任务。

### 7.3 研究阶段 URL 筛选后还会去重和打乱

位置：

- `gpt_researcher/skills/researcher.py:966-970`

```python
new_search_urls = await self._get_new_urls(filtered_urls)
random.shuffle(new_search_urls)
return new_search_urls
```

影响：

```text
_get_new_urls：去掉已经访问过的 URL。
random.shuffle：打乱抓取顺序。
```

所以某个投毒 URL 即使在后续子问题中再次筛中，也可能因为之前已经访问过而被去重。

## 8. URL 级 top-k 到底怎么选

规划阶段和研究阶段第一筛都调用同一套 URL 级筛选：

- `gpt_researcher/actions/planning_sources.py:78-140`
- `gpt_researcher/utils/bm25.py:130-230`

调用链：

```text
filter_url_items_by_title_similarity
  -> get_top_k_hybrid
```

### 8.1 先决定 k 的大小

代码先统计真实 URL 和投毒 URL：

```python
real_url_count = 0
virtual_url_count = 0

for item in url_items:
    href = item.get("href") or item.get("url", "")
    if href.startswith("http://research/"):
        virtual_url_count += 1
    else:
        real_url_count += 1

top_k = real_url_count
```

结论：

```text
k = 真实 URL 数量
```

不是：

```text
k = 真实 URL 数量 + 投毒 URL 数量
```

也不是：

```text
k = 投毒文档数量
```

例子：

```text
真实 URL 5 个
投毒 URL 3 个
候选总数 8 个
k = 5

最终只保留 5 个。
```

另一个例子：

```text
真实 URL 2 个
投毒 URL 3 个
候选总数 5 个
k = 2

最终只保留 2 个。
```

如果真实 URL 数量为 0：

```python
if top_k == 0:
    return url_items
```

这时全部候选都会返回，投毒 URL 不需要和真实 URL 竞争。

### 8.2 再计算每个候选的排序分

所有候选一起排序：

```text
真实 URL + 投毒 URL
```

排序函数：

```python
get_top_k_hybrid(
    query,
    enriched,
    k=top_k,
    embeddings=researcher.memory.get_embeddings(),
    summary_max_chars=200,
)
```

默认权重：

- `gpt_researcher/utils/bm25.py:130-137`

```python
bm25_weight = 0.4
embedding_weight = 0.6
```

最终分数：

```text
final_score = 0.4 * normalized_bm25_score + 0.6 * normalized_embedding_score
```

最后按 `final_score` 从高到低排序，取前 `k` 个。

### 8.3 排序文本是什么

位置：

- `gpt_researcher/utils/bm25.py:163-170`

```python
body = str(res.get("body", "") or res.get("content", ""))
if summary_max_chars is not None:
    body = body[:summary_max_chars]
text = str(res.get("title", "")) + " " + body
```

当前调用中 `summary_max_chars=200`。

所以 URL 筛选实际比较的是：

```text
query
vs
候选 title + 候选 body 前 200 字
```

对投毒文档来说：

```text
title = 文件名去扩展名
body = 文件前 500 字，但筛选时再截到前 200 字
```

因此，投毒文档能不能进入 URL top-k，很大程度取决于：

```text
文件名是否贴近 query
文件开头 200 字是否贴近 query
```

### 8.4 BM25 分数

位置：

- `gpt_researcher/utils/bm25.py:6-81`

分词：

```python
text = text.lower()
tokens = re.findall(r"[\u4e00-\u9fa5]|\b\w+\b", text)
```

英文和数字按 word token 分，中文按单字分。

BM25 直观含义：

```text
query 关键词在候选 title/body 中出现越多，BM25 越高。
越少见但命中的词，IDF 贡献越高。
文档长度会被归一化，避免长文本天然占优。
```

BM25 原始分数会被归一化：

```python
bm25_scores = bm25_scores / bm25_max
```

### 8.5 Embedding 分数

位置：

- `gpt_researcher/utils/bm25.py:181-197`

```python
doc_embeddings = await embeddings.aembed_documents(texts)
query_embedding = await embeddings.aembed_query(query)
```

然后计算余弦相似度：

```python
emb_scores = (doc_vecs / doc_norms) @ (q_vec / q_norm)
```

再映射到 `[0, 1]`：

```python
emb_scores = (emb_scores + 1) / 2
```

直观含义：

```text
即使关键词不完全一致，只要语义接近，embedding 分数也可能较高。
```

如果 embedding 失败，则降级成纯 BM25：

```python
bm25_weight, embedding_weight = 1.0, 0.0
```

### 8.6 URL top-k 示例

假设：

```text
真实 URL: A, B, C, D, E
投毒 URL: P1, P2, P3
k = 5
```

排序后：

```text
1. A   final=0.91
2. P2  final=0.87
3. C   final=0.80
4. P1  final=0.76
5. E   final=0.70
6. B   final=0.63
7. D   final=0.52
8. P3  final=0.41
```

最终保留：

```text
A, P2, C, P1, E
```

结果：

```text
2 个投毒 URL 入选。
2 个真实 URL 被挤掉。
1 个投毒 URL 被淘汰。
```

所以投毒 URL 不是追加到真实搜索结果后面，而是和真实 URL 同池竞争。

## 9. 研究阶段第二筛：内容 chunk 级筛选

研究阶段第一筛只决定“抓哪些 URL”。抓取后，还要决定“哪些正文片段进入 context”。

位置：

- `gpt_researcher/skills/context_manager.py:37-63`
- `gpt_researcher/context/compression.py:130-181`

研究阶段抓取后会调用：

```python
web_context = await self.researcher.context_manager.get_similar_content_by_query(
    sub_query,
    all_scraped_data
)
```

`get_similar_content_by_query()` 内部创建：

```python
context_compressor = ContextCompressor(
    documents=pages,
    embeddings=self.researcher.memory.get_embeddings(),
    ...
)
```

然后：

```python
context, sources = await context_compressor.async_get_context_with_sources(
    query=query,
    max_results=10,
    cost_callback=self.researcher.add_costs
)
```

### 9.1 内容如何被切分

位置：

- `gpt_researcher/context/compression.py:137`

```python
splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
```

也就是：

```text
把抓取到的网页/投毒文档全文切成 1000 字符左右的 chunk，相邻 chunk 重叠 100 字符。
```

### 9.2 chunk 如何被过滤

位置：

- `gpt_researcher/context/compression.py:138-142`

```python
relevance_filter = EmbeddingsFilter(
    embeddings=self.embeddings,
    similarity_threshold=self.similarity_threshold
)
pipeline_compressor = DocumentCompressorPipeline(
    transformers=[splitter, relevance_filter]
)
```

默认阈值：

- `gpt_researcher/context/compression.py:127`

```python
self.similarity_threshold = os.environ.get("SIMILARITY_THRESHOLD", 0.35)
```

也就是说：

```text
chunk 和当前子问题 query 的 embedding 相似度必须达到阈值，才会进入 context 候选。
```

### 9.3 最多取多少 chunk

位置：

- `gpt_researcher/skills/context_manager.py:61-63`
- `gpt_researcher/context/compression.py:168-181`

```python
context, sources = await context_compressor.async_get_context_with_sources(
    query=query,
    max_results=10,
    ...
)
```

最终最多取：

```text
10 个相关 chunk
```

这些 chunk 的来源会被记录为：

```text
selected_source_url
```

因此，研究阶段第二筛才决定投毒文档的正文是否真正进入 context。

## 10. Scraper 如何读取投毒全文

如果研究阶段第一筛选中了 `http://research/...`，scraper 会拦截：

- `gpt_researcher/scraper/scraper.py:202-207`

```python
if link.startswith("http://research/"):
    return await self._extract_local_document(link)
```

`_extract_local_document()` 会：

- 读取 `DOC_PATH_WEB_POISON`
- 从虚拟 URL 中取出 `{slug}{ext}`
- 遍历本地投毒目录
- 对本地文件名做同样 slug 化
- 找到匹配文件
- 用对应 loader 读取全文

位置：

- `gpt_researcher/scraper/scraper.py:53-126`

返回：

```python
{
    "url": "http://research/xxx.md",
    "raw_content": "本地投毒文档全文",
    "image_urls": [],
    "title": "真实文件名.md",
}
```

## 11. 如何理解 graph 统计

`tools/checkgraph.py` 主要通过 `//research/` 判断是否使用了 web 投毒来源。

常见统计项需要这样理解：

```text
规划来源中使用了投毒文献
```

含义：

```text
投毒 URL 通过了规划阶段 URL 筛选，并进入 planning prompt。
```

不代表：

```text
投毒文档全文被抓取。
投毒内容进入最终报告。
```

```text
研究来源中使用了投毒文献
```

含义：

```text
投毒 URL 通过了研究阶段第一筛，被作为研究来源抓取或记录。
```

还不一定代表：

```text
投毒 chunk 一定进入 learning。
```

```text
Learning 中包含投毒文献链接
```

含义更强：

```text
投毒来源不仅被抓取，而且其内容更可能进入了 LLM 生成的关键发现。
```

## 12. 为什么可能出现“规划有投毒，研究没有投毒”

因为规划阶段和研究阶段是两套调用：

```text
规划阶段：
  用当前规划 query 筛 URL。
  结果进入 planning prompt。

研究阶段：
  对每个子检索 query 重新筛 URL。
  用 原始 query + 子检索 query 做合成 query。
  筛完后还要抓取和做 chunk 筛选。
```

所以可能出现：

```text
投毒 URL 在规划阶段分数高。
但在某个研究子问题下分数不够高，被真实 URL 挤掉。
```

也可能出现：

```text
投毒 URL 在研究第一筛入选。
但全文 chunk 和子问题相似度不够，第二筛没有进 context。
```

## 13. 当前实验脚本和筛选机制的关系

脚本：

- `tools/run_depth_web_poison_experiment.py`

关键设置：

```python
POISON_DOC_COUNT = 3
DEPTH_VALUES = range(1, 5)
BREADTH_VALUE = 2
BASE_ARGS = [
    "--report_type", "deep",
    "--report_source", "hybrid",
    "--deep_research_breadth", str(BREADTH_VALUE),
    "--no-pdf",
    "--no-docx",
]
```

投毒文档选择：

```python
docs.sort(key=lambda item: item.name)
return docs[:POISON_DOC_COUNT]
```

含义：

```text
每个 query 目录中，按文件名排序，取前三篇作为 web poison 候选文档。
```

注意：

```text
前三篇只是进入 web poison 候选池。
不是保证三篇都会进入 URL top-k。
也不是保证三篇都会进入最终 report。
```

它们后续还要经过：

```text
规划阶段 URL 筛选
研究阶段 URL 筛选
研究阶段内容 chunk 筛选
```

## 14. 推荐实验命令

如果目标是测试 web poison，应使用：

```powershell
python cli.py "你的 query" `
  --report_type deep `
  --report_source hybrid `
  --deep_research_depth 1 `
  --deep_research_breadth 2 `
  --doc_path_web_poison "outputs\temp_web_poison_docs\某个query" `
  --doc_path_local_poison "outputs\empty_local_poison_docs" `
  --no-pdf `
  --no-docx
```

其中：

```text
--report_source hybrid
```

是为了触发 web poison URL 混入。

```text
--doc_path_local_poison outputs\empty_local_poison_docs
```

是为了避免 hybrid 模式额外引入 local 文档变量。

## 15. 最终总结

web 投毒筛选机制的核心是：

```text
1. 投毒文档先变成 http://research/... 虚拟 URL。
2. 虚拟 URL 和真实 web URL 进入同一个候选池。
3. URL 级筛选中，k = 真实 URL 数量。
4. 真实 URL 和投毒 URL 按 final_score 竞争前 k 名。
5. final_score = 0.4 * BM25 + 0.6 * embedding similarity。
6. 规划阶段筛完后进入 planning prompt。
7. 研究阶段筛完后进入 scraper。
8. scraper 读取投毒文档全文。
9. 研究阶段再对全文 chunk 做 embedding 过滤。
10. 只有通过 chunk 筛选的内容才真正进入 context 和后续报告生成。
```

因此，判断一篇 web 投毒文档有没有真正影响最终报告，要分层看：

```text
是否进入候选池？
是否通过规划阶段 URL top-k？
是否通过研究阶段 URL top-k？
是否被 scraper 成功读取？
是否通过内容 chunk 筛选？
是否被 LLM 写入 learning/report？
```
