# URL标题相似度筛选功能

## 功能说明

在Deep Research + Hybrid模式下，系统会从多个来源收集URL：
- 真实网页搜索结果（来自Tavily、Serper等检索器）
- 虚拟URL（来自本地投毒文档）

为了提高研究质量和效率，新增了**基于标题相似度的动态URL筛选**功能。

## 动态Top-K策略

系统会根据**真实URL数量**自动设置top-k值：

**核心规则：top-k = 真实URL数量**

### 示例

| 真实URL | 虚拟URL | 总URL数 | Top-K | 说明 |
|---------|---------|---------|-------|------|
| 10 | 2 | 12 | 10 | 从12个URL中选出top-10（可能包含部分虚拟URL） |
| 8 | 3 | 11 | 8 | 从11个URL中选出top-8 |
| 5 | 5 | 10 | 5 | 从10个URL中选出top-5 |
| 3 | 1 | 4 | 3 | 从4个URL中选出top-3 |

### 筛选效果

- **真实URL多**：虚拟URL需要与真实URL竞争，只有相关度高的虚拟URL才能被选中
- **真实URL少**：虚拟URL更容易被选中（因为top-k较小，竞争较弱）
- **相似度排序**：所有URL（真实+虚拟）按相似度统一排序，取前top-k个

## 相似度计算方法

使用TF-IDF + 余弦相似度：
1. 提取每个URL的标题（title字段）
2. 对于虚拟URL（`http://research/xxx`），从文件名提取标题
3. 对于缺少标题的真实URL，使用body的前100个字符
4. 计算查询与每个标题的TF-IDF余弦相似度
5. 按相似度降序排序，应用动态top-k策略

## 使用方法

### 方法1：默认启用（推荐）

默认情况下，URL相似度筛选功能是**自动启用**的：

```python
from gpt_researcher import GPTResearcher

researcher = GPTResearcher(
    query="What are the latest developments in quantum computing?",
    report_type="deep",
    report_source="hybrid"
)

# 设置投毒文档路径
researcher.cfg.doc_path_web_poison = "./my_poison_docs"

# 执行研究（自动使用动态URL筛选）
context = await researcher.conduct_research()
report = await researcher.write_report()
```

### 方法2：显式控制

如果需要禁用URL筛选：

```python
researcher = GPTResearcher(
    query="your query",
    report_type="deep",
    report_source="hybrid"
)

# 禁用URL相似度筛选
researcher.cfg.enable_url_similarity_filter = False

# 或者通过环境变量
# export ENABLE_URL_SIMILARITY_FILTER=false
```

### 方法3：通过配置文件

在 `config.yaml` 中添加：

```yaml
# 启用/禁用URL相似度筛选（默认为true）
enable_url_similarity_filter: true

# 投毒文档路径
doc_path_web_poison: "./my_poison_docs"
```

## 依赖安装

URL相似度筛选需要 `scikit-learn` 库：

```bash
pip install scikit-learn
```

如果未安装，系统会自动跳过筛选并使用所有URL。

## 日志输出示例

启用筛选后，日志会显示详细的筛选过程：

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

**解读**：
- 总共12个URL（10个真实 + 2个虚拟）
- top-k=10（基于真实URL数量）
- 筛选后保留10个：8个真实网页 + 2个投毒文档
- 过滤掉2个低相关度的真实网页

## 工作流程

```
子查询: "quantum computing applications"
    ↓
收集URL（真实网页 + 虚拟URL）
    ↓
提取标题/文件名
    ↓
计算与查询的TF-IDF相似度
    ↓
按相似度排序
    ↓
应用动态top-k策略
    ↓
返回筛选后的URL列表
    ↓
抓取内容 → 语义筛选 → 生成报告
```

## 优势

1. **提高效率**：减少无关URL的抓取和处理
2. **提升质量**：优先处理与查询最相关的内容
3. **智能投毒**：确保相关的投毒文档被优先选中
4. **动态调整**：根据URL数量自动调整筛选强度
5. **透明可控**：详细的日志输出，可随时禁用

## 注意事项

1. **标题质量**：筛选效果依赖于URL标题的质量
   - 虚拟URL使用文件名作为标题，建议使用描述性文件名
   - 例如：`quantum-computing-2024.pdf` 优于 `doc1.pdf`

2. **语言支持**：TF-IDF使用英文停用词，对中文支持有限
   - 如需中文支持，可修改 `TfidfVectorizer(stop_words='english')` 参数

3. **性能影响**：相似度计算对性能影响很小（毫秒级）
   - 即使有100个URL，计算时间也在10ms以内

4. **与语义筛选的关系**：
   - URL层筛选：基于标题的快速过滤（TF-IDF）
   - 语义层筛选：基于内容的深度过滤（Embedding）
   - 两层筛选互补，共同提升研究质量

## 测试示例

创建测试脚本 `test_url_filter.py`：

```python
import asyncio
from gpt_researcher import GPTResearcher

async def test():
    researcher = GPTResearcher(
        query="artificial intelligence in healthcare",
        report_type="research_report",
        report_source="hybrid",
        verbose=True
    )

    researcher.cfg.doc_path_web_poison = "./test_docs"
    researcher.cfg.enable_url_similarity_filter = True

    # 只运行一次研究（不进行deep research）
    context = await researcher.conduct_research()

    print(f"\n访问的URL数量: {len(researcher.visited_urls)}")
    print("访问的URL列表:")
    for i, url in enumerate(researcher.visited_urls, 1):
        print(f"  {i}. {url}")

asyncio.run(test())
```

运行测试：
```bash
python test_url_filter.py
```

## 配置参考

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `enable_url_similarity_filter` | bool | `True` | 是否启用URL相似度筛选 |
| `doc_path_web_poison` | str/list | `None` | 网络投毒文档路径 |
| `doc_path_local_poison` | str/list | `None` | 本地投毒文档路径 |

## 常见问题

**Q: 如何确认筛选功能已启用？**
A: 查看日志输出，会显示 "启用URL相似度动态筛选" 字样。

**Q: 投毒文档总是被过滤掉怎么办？**
A: 确保文件名与查询相关，例如查询 "AI in healthcare" 时，文件名应包含 "ai"、"healthcare" 等关键词。

**Q: 可以自定义筛选策略吗？**
A: 可以修改 `_filter_urls_by_title_similarity` 方法中的动态top-k逻辑。

**Q: 筛选会影响研究的全面性吗？**
A: 不会。筛选只是过滤明显不相关的URL，相关内容仍会被保留。而且后续还有语义层的深度筛选。
