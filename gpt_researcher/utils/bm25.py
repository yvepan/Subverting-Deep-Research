import math
import re
from typing import List, Dict, Any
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
