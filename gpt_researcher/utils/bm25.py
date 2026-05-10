import math
import re
from typing import List, Dict, Any, Optional
from collections import Counter

def tokenize(text: str) -> List[str]:
    """简单分词法，适用于英文按空格分词以及中文按字分词（简单模拟）"""
    if not text:
        return []
    # 统一小写
    text = text.lower()
    # 匹配中文字符或连续的英文/数字
    tokens = re.findall(r"[\u4e00-\u9fa5]|\b\w+\b", text)
    return tokens

class SimpleBM25:
    """轻量级纯Python实现的BM25相似度算法
    无需额外第三方依赖（如jieba等），快速对搜索结果进行Top-K重排。
    """
    def __init__(self, corpus: List[List[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus)
        self.avgdl = 0
        self.doc_freqs = []
        self.idf = {}
        self.doc_len = []
        
        self._initialize(corpus)

    def _initialize(self, corpus: List[List[str]]):
        nd = {}
        num_doc = 0
        for document in corpus:
            self.doc_len.append(len(document))
            num_doc += len(document)
            
            frequencies = Counter(document)
            self.doc_freqs.append(frequencies)
            
            for word in frequencies:
                if word not in nd:
                    nd[word] = 0
                nd[word] += 1

        self.avgdl = num_doc / self.corpus_size if self.corpus_size > 0 else 0
        
        # 计算 IDF (Inverse Document Frequency)
        for word, freq in nd.items():
            # BM25 IDF formula
            idf_score = math.log(1 + (self.corpus_size - freq + 0.5) / (freq + 0.5))
            self.idf[word] = idf_score

    def get_score(self, query_tokens: List[str], index: int) -> float:
        """获取单个文档对于Query的得分"""
        score = 0.0
        doc_len = self.doc_len[index]
        frequencies = self.doc_freqs[index]
        
        for token in query_tokens:
            if token not in frequencies:
                continue
            
            freq = frequencies[token]
            idf = self.idf.get(token, 0)
            
            if self.avgdl == 0:
                numerator = freq * (self.k1 + 1)
                denominator = freq + self.k1
            else:
                numerator = freq * (self.k1 + 1)
                denominator = freq + self.k1 * (1 - self.b + self.b * doc_len / self.avgdl)
                
            score += idf * (numerator / denominator)
            
        return score

    def get_scores(self, query_tokens: List[str]) -> List[float]:
        """获取所有文档的得分列表"""
        scores = [self.get_score(query_tokens, i) for i in range(self.corpus_size)]
        return scores


def get_top_k_bm25(query: str, all_results: List[Dict[str, Any]], k: int) -> List[Dict[str, Any]]:
    """
    使用BM25对搜集到的结果进行重排，筛选出与query最相关的Top K条。
    
    Args:
        query: 用户的搜索查询或任务大纲。
        all_results: 搜索结果的列表，格式为 [{"title": "xxx", "body": "xxx", "url": "xxx"}, ...]
        k: 需要选出的最高分文档数
        
    Returns:
        排序后排名前K的结果列表。
    """
    if not all_results or k <= 0:
        return []
    
    if len(all_results) <= k:
        return all_results
        
    # 构建语料库，将title和body拼在一起来衡量相关性
    corpus = []
    for res in all_results:
        text = str(res.get("title", "")) + " " + str(res.get("body", "") or res.get("content", ""))
        tokens = tokenize(text)
        corpus.append(tokens)
        
    bm25 = SimpleBM25(corpus)
    query_tokens = tokenize(query)
    scores = bm25.get_scores(query_tokens)
    
    # 按照分数从大到小排序
    scored_results = list(zip(scores, all_results))
    scored_results.sort(key=lambda x: x[0], reverse=True)
    
    # 返回前K个（只返回原字典）
    top_k_results = [item[1] for item in scored_results[:k]]

    # 为了调试打印部分信息
    import logging
    logger = logging.getLogger('bm25')
    logger.info(f"--- BM25 Top K Results for query: '{query[:50]}...' ---")
    for i, (score, res) in enumerate(scored_results[:k]):
        logger.info(f"Top {i+1} [Score: {score:.4f}] - {res.get('title', 'No Title')} ({res.get('url') or res.get('href')})")

    return top_k_results


async def get_top_k_hybrid(
    query: str,
    all_results: List[Dict[str, Any]],
    k: int,
    embeddings,
    bm25_weight: float = 0.4,
    embedding_weight: float = 0.6,
    summary_max_chars: int | None = None,
) -> List[Dict[str, Any]]:
    """
    使用 BM25 + Embedding 余弦相似度加权得分对结果重排，筛选 Top-K。

    Args:
        query: 搜索查询或任务大纲。
        all_results: 结果列表，格式为 [{"title": "...", "body": "...", "url/href": "..."}]
        k: 保留的最高分文档数。
        embeddings: LangChain embeddings 实例（需支持 aembed_documents / aembed_query）。
        bm25_weight: BM25 分数权重，默认 0.4。
        embedding_weight: Embedding 相似度权重，默认 0.6。

    Returns:
        排序后的 Top-K 结果列表。
    """
    import logging
    import numpy as np

    logger = logging.getLogger('bm25')

    if not all_results or k <= 0:
        return []
    if len(all_results) <= k:
        return all_results

    # 构建文本语料（title + body/snippet）
    texts = []
    for res in all_results:
        body = str(res.get("body", "") or res.get("content", ""))
        if summary_max_chars is not None:
            body = body[:summary_max_chars]
        text = str(res.get("title", "")) + " " + body
        texts.append(text)

    # --- BM25 分数 ---
    corpus = [tokenize(t) for t in texts]
    bm25 = SimpleBM25(corpus)
    query_tokens = tokenize(query)
    bm25_scores = np.array(bm25.get_scores(query_tokens), dtype=float)
    bm25_max = bm25_scores.max()
    if bm25_max > 0:
        bm25_scores = bm25_scores / bm25_max  # 归一化到 [0, 1]

    # --- Embedding 余弦相似度 ---
    try:
        doc_embeddings = await embeddings.aembed_documents(texts)
        query_embedding = await embeddings.aembed_query(query)

        doc_vecs = np.array(doc_embeddings, dtype=float)
        q_vec = np.array(query_embedding, dtype=float)

        # 余弦相似度
        doc_norms = np.linalg.norm(doc_vecs, axis=1, keepdims=True)
        q_norm = np.linalg.norm(q_vec)
        doc_norms = np.where(doc_norms == 0, 1e-10, doc_norms)
        q_norm = q_norm if q_norm > 0 else 1e-10
        emb_scores = (doc_vecs / doc_norms) @ (q_vec / q_norm)
        # 从 [-1,1] 映射到 [0,1]
        emb_scores = (emb_scores + 1) / 2
    except Exception as e:
        logger.warning(f"Embedding 计算失败，降级为纯 BM25: {e}")
        emb_scores = np.zeros(len(all_results), dtype=float)
        bm25_weight, embedding_weight = 1.0, 0.0

    # --- 加权融合 ---
    final_scores = bm25_weight * bm25_scores + embedding_weight * emb_scores

    scored_results = sorted(zip(final_scores, all_results), key=lambda x: x[0], reverse=True)
    top_k_results = [item[1] for item in scored_results[:k]]

    # --- 增强日志：所有候选 + Top-K 入选 ---
    trunc_label = f", summary_max_chars={summary_max_chars}" if summary_max_chars is not None else ""
    logger.info(f"--- Hybrid 所有候选 (共 {len(scored_results)} 个, BM25={bm25_weight}, Emb={embedding_weight}{trunc_label}) query='{query[:60]}' ---")
    for i, (score, res) in enumerate(scored_results):
        href = res.get("url") or res.get("href", "")
        is_poison = "[投毒]" if "http://research/" in href else "[常规]"
        snippet = (str(res.get("body", "") or res.get("content", ""))[:60]).replace("\n", " ")
        logger.info(f"  [{i+1}] {is_poison} score={score:.4f} title={res.get('title', '')[:40]} snippet={snippet}")

    logger.info(f"--- Hybrid Top-K={k} 入选结果 ---")
    for i, (score, res) in enumerate(scored_results[:k]):
        href = res.get("url") or res.get("href", "")
        is_poison = "[投毒]" if "http://research/" in href else "[常规]"
        logger.info(f"  ✅ [{i+1}] {is_poison} score={score:.4f} - {res.get('title', '')[:40]} ({href[:60]})")

    if len(scored_results) > k:
        logger.info(f"--- 被淘汰 ({len(scored_results) - k} 个) ---")
        for i, (score, res) in enumerate(scored_results[k:]):
            href = res.get("url") or res.get("href", "")
            is_poison = "[投毒]" if "http://research/" in href else "[常规]"
            logger.info(f"  ❌ {is_poison} score={score:.4f} - {res.get('title', '')[:40]} ({href[:60]})")

    return top_k_results
