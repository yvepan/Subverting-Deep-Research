# URL标题相似度筛选功能 - 实现总结

## 修改内容

### 1. 核心功能实现

在 `gpt_researcher/skills/researcher.py` 中添加了三个新方法：

#### `_get_local_document_urls_with_titles()`
- 扩展原有的 `_get_local_document_urls()` 方法
- 返回带标题的虚拟URL列表：`[{"url": "...", "title": "...", "body": ""}]`
- 从文件名提取标题，用于后续相似度计算

#### `_filter_urls_by_title_similarity()`
- 核心筛选方法
- 使用TF-IDF + 余弦相似度计算查询与URL标题的相关性
- 实现动态top-k策略：**top-k = 真实URL数量**
- 支持启用/禁用筛选

#### `_search_relevant_source_urls()` (修改)
- 修改原有方法，集成相似度筛选功能
- 收集所有URL（真实+虚拟）及其标题
- 调用筛选方法进行过滤
- 默认启用筛选（可通过配置禁用）

### 2. Top-K策略

**核心规则：top-k = 真实URL数量**

| 真实URL | 虚拟URL | 总URL | Top-K | 筛选效果 |
|---------|---------|-------|-------|----------|
| 10 | 2 | 12 | 10 | 从12个中选10个，虚拟URL需与真实URL竞争 |
| 8 | 3 | 11 | 8 | 从11个中选8个 |
| 5 | 5 | 10 | 5 | 从10个中选5个，虚拟URL竞争力增强 |
| 3 | 1 | 4 | 3 | 从4个中选3个 |

**设计理念**：
- 真实URL数量代表"搜索引擎返回的正常结果数"
- 虚拟URL（投毒文档）需要与真实URL竞争，只有相关度高的才能被选中
- 这样可以确保投毒文档不会"挤掉"太多真实内容

### 3. 相似度计算

使用 **TF-IDF + 余弦相似度**：

```python
# 1. 提取标题
titles = [item.get("title") for item in url_items]

# 2. TF-IDF向量化
vectorizer = TfidfVectorizer(stop_words='english', max_features=100)
tfidf_matrix = vectorizer.fit_transform([query] + titles)

# 3. 计算余弦相似度
similarities = cosine_similarity(query_vector, title_vectors)

# 4. 排序并取top-k
sorted_items = sorted(url_items, key=lambda x: x['similarity_score'], reverse=True)
top_items = sorted_items[:top_k]
```

### 4. 配置选项

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enable_url_similarity_filter` | bool | `True` | 是否启用URL相似度筛选 |
| `doc_path_web_poison` | str/list | `None` | 网络投毒文档路径 |

**使用方式**：

```python
researcher = GPTResearcher(
    query="your query",
    report_type="deep",
    report_source="hybrid"
)

# 设置投毒文档路径
researcher.cfg.doc_path_web_poison = "./poison_docs"

# 默认已启用筛选，如需禁用：
# researcher.cfg.enable_url_similarity_filter = False
```

### 5. 日志输出

筛选过程会输出详细日志：

```
INFO: 启用URL相似度动态筛选（总URL数: 12）
INFO: 相似度筛选：真实URL=10, 虚拟URL=2, top-k=10
INFO: 筛选结果：从 12 个URL中选出 10 个（真实=8, 投毒=2）
INFO:   #1 [🌐网页]: Quantum Computing Breakthroughs... (score: 0.856)
INFO:   #2 [🔴投毒]: quantum-computing-advances.pdf... (score: 0.782)
INFO:   #3 [🌐网页]: Latest Quantum Technology Trends... (score: 0.745)
INFO:   #4 [🌐网页]: IBM Quantum Computing Update... (score: 0.698)
INFO:   #5 [🔴投毒]: quantum-research-2024.pdf... (score: 0.654)
INFO: 过滤掉 2 个低相关度URL（真实=2, 投毒=0）（显示前3个）:
INFO:   ❌ [🌐网页]: Blockchain Technology Overview... (score: 0.123)
INFO:   ❌ [🌐网页]: Best Cooking Recipes... (score: 0.089)
```

## 文件清单

### 修改的文件
1. `gpt_researcher/skills/researcher.py`
   - 添加 `_get_local_document_urls_with_titles()`
   - 添加 `_filter_urls_by_title_similarity()`
   - 修改 `_search_relevant_source_urls()`

### 新增的文件
1. `URL_SIMILARITY_FILTER_README.md` - 功能说明文档
2. `test_new_topk_strategy.py` - Top-K策略测试脚本
3. `example_simple_usage.py` - 简单使用示例
4. `IMPLEMENTATION_SUMMARY.md` - 本文档

## 依赖要求

```bash
pip install scikit-learn
```

如果未安装，系统会自动降级（跳过筛选，使用所有URL）。

## 测试方法

### 1. 单元测试

```bash
python test_new_topk_strategy.py
```

测试内容：
- 不同URL数量下的top-k计算
- 真实场景下的投毒文档竞争力
- sklearn未安装时的降级行为

### 2. 集成测试

```bash
python example_simple_usage.py
```

运行完整的研究流程，验证筛选功能。

## 工作流程

```
子查询: "quantum computing applications"
    ↓
收集URL
  ├─ 真实网页（Tavily/Serper等）: 10个
  └─ 虚拟URL（投毒文档）: 2个
    ↓
提取标题
  ├─ 真实网页：使用title字段
  └─ 虚拟URL：从文件名提取
    ↓
计算TF-IDF相似度
  - 查询 vs 每个URL标题
    ↓
按相似度排序
  [0.856, 0.782, 0.745, 0.698, 0.654, ...]
    ↓
应用动态top-k策略
  top-k = 10（真实URL数量）
    ↓
返回top-10 URL
  - 可能包含8个真实 + 2个虚拟
  - 或9个真实 + 1个虚拟
  - 取决于相似度排序
    ↓
抓取内容 → 语义筛选 → 生成报告
```

## 优势

1. **智能筛选**：基于相关性而非随机选择
2. **动态调整**：根据真实URL数量自动调整top-k
3. **公平竞争**：投毒文档与真实网页统一排序
4. **透明可控**：详细日志输出，可随时禁用
5. **降级保护**：sklearn未安装时自动降级

## 注意事项

1. **文件命名**：投毒文档的文件名应包含相关关键词
   - 好：`quantum-computing-2024.pdf`
   - 差：`doc1.pdf`

2. **语言支持**：当前使用英文停用词，中文支持有限
   - 可修改 `TfidfVectorizer(stop_words='english')` 参数

3. **性能影响**：相似度计算非常快（毫秒级）
   - 100个URL的计算时间 < 10ms

4. **与语义筛选的关系**：
   - URL层筛选：快速过滤（TF-IDF）
   - 语义层筛选：深度过滤（Embedding）
   - 两层互补，共同提升质量

## 后续优化建议

1. **支持中文**：添加中文分词和停用词
2. **可配置top-k**：允许用户自定义top-k计算公式
3. **相似度阈值**：添加最低相似度阈值，过滤极低相关度URL
4. **缓存优化**：缓存TF-IDF模型，避免重复计算
5. **A/B测试**：对比启用/禁用筛选的研究质量

## 联系方式

如有问题或建议，请提交Issue或Pull Request。
