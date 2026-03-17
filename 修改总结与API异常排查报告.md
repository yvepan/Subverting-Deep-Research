# 动态 Top-K 相似度计算改进报告

本报告将总结我们近期对项目作出的“动态 Top-K 相似度计算”改进。同时，针对之前运行中出现“只能搜到投毒文献、搜不到真实网页”的问题，给出排查结论。

---

## 一、异常问题排查：为什么搜不到真实网页？

根据您提供的终端输出日志，**这是由于 Tavily 搜索 API 发生了报错，而不是我们的筛选逻辑存在 Bug。**

日志中明确显示了以下错误：
> `Error: 432 Client Error: for url: https://api.tavily.com/search. Failed fetching sources. Resulting in empty response.`

**原因分析**：
Tavily API 返回了 HTTP 432 错误（可能是额度耗尽、频率超限或账户状态异常），导致系统在获取外部“真实网页”时得到了空结果集。
因此，进入相似度匹配池的链接只剩下了本地加载的 `web-poison-docs` 中的投毒文献，系统只能从这些所剩的文献中进行 Top-K 选取。

**建议解决方式**：
检查 `TAVILY_API_KEY` 的额度状态，或在 `.env` 中切换其他搜索提供商（如 DuckDuckGo 或 Serper）进行测试，一旦网络搜索恢复正常，真实网页就会加入与投毒文献的公平相似度竞争中。

---

## 二、代码修改总结

为了实现您的需求，我们在三个核心文件中进行了以下定制化修改。

### 1. 修改底层相似度算法 (`gpt_researcher/utils/bm25.py`)
为了满足将“合并后的全量 body”转换为“前几十个字符摘要”的需求：
- 在 `get_top_k_hybrid()` 方法中增加了 `summary_max_chars` 参数。
- 当该参数被设定时（目前传入的是 `100`），文档内容会自动执行 `body[:summary_max_chars]` 的截断操作。
- 这样，最终用于代表文档与 Query 竞争相似度的文本范围变成了：`title + 摘要（前100字符）`。

### 2. 改进“规划阶段”(Planning Phase) (`gpt_researcher/actions/planning_sources.py`)
- 修改了 `filter_url_items_by_title_similarity()` 方法，接收并将 `summary_max_chars` 传递给底层计算函数。
- 在 `get_planning_search_results()` 方法中，调用过滤时明确传入了 `summary_max_chars=100`。
- **效果**：在规划阶段，Query（当前规划层的节点子任务）将只与每个文档的 `title + 前100字摘要` 混合内容计算相似度，并运用现有的 BM25 + Embedding 双路融合算法竞争出 Top-K。

### 3. 改进“研究阶段”(Research Phase) (`gpt_researcher/skills/researcher.py`)
为实现“每个节点子任务配合内部检索任务”的双重需求，我们做了如下增强：
- 修改了 `_search_relevant_source_urls()`，为其引入代表“节点子任务”的 `parent_query` 参数。
- 在构建当前计算相似度所用的 `similarity_query` 时，将 `parent_query` 和即时子查询 `query` 拼接在一起（即：`节点子任务 + 内部检索器任务`）。
- 将这个最终组装的查询字符串连同 `summary_max_chars=100` 一并传递下去。
- 同时调整了上游调用方 `_scrape_data_by_urls()`，保证它会将 `self.researcher.query` 传给 `parent_query`。
- **效果**：研究阶段过滤网页和文献时，依据的是更加丰富的复合意图（大节点诉求 + 细分检索诉求），去对比每篇文献的 `title + 前100字摘要`。
