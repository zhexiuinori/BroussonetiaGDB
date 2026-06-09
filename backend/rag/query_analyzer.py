"""Query 特征分析器。

输入：用户 query 字符串
输出：结构化特征 dict，retriever 据此动态决定 use_hybrid / use_rerank / 权重

特征列表：
  - length / length_bucket       字符数 + 短/中/长分桶
  - english_ratio                英文字符占比
  - english_proper_nouns         大写开头的英文专有名词 (BLAST, BpMYB1)
  - tech_terms                   已知技术术语 (BLAST, SSR, GWAS, MYB, NAC ...)
  - has_species_name             是否含拉丁学名 (Broussonetia papyrifera)
  - is_question                  是否疑问句式 (吗 / 怎么 / 什么 / why / how)

设计原则：
  - 纯函数，无外部依赖（不读 config / 不读 tuning），方便单测
  - 与 retriever._extract_query_entities 兼容（gene / species 正则同源）
  - 用 doctest 验证关键规则
"""
from __future__ import annotations

import re
from typing import Any


GENE_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*\d+[A-Za-z0-9]*\b")
SPECIES_RE = re.compile(r"\b[A-Z][a-z]{2,}\s+[a-z]{3,}\b")
PROPER_NOUN_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{2,}\b")

KNOWN_TECH_TERMS: set[str] = {
    "BLAST", "BLASTN", "BLASTX", "BLASTP", "TBLASTN",
    "SSR", "ISSR", "GWAS", "QTL", "SNP", "InDel",
    "MYB", "NAC", "WRKY", "bZIP", "AP2",
    "GO", "KEGG", "COG", "Pfam",
    "NCBI", "EBI", "DDBJ", "UniProt", "PDB",
    "RNA-Seq", "RNAseq", "ChIP-Seq", "ATAC-Seq",
    "FASTA", "FASTQ", "GFF", "GTF", "BED", "VCF",
    "CRISPR", "Cas9", "sgRNA",
    "HMM", "HMMER",
    "FPKM", "TPM",
}

QUESTION_SUFFIX_ZH = ("吗", "怎么", "为什么", "如何", "什么", "哪个", "多少", "哪")
QUESTION_WORD_EN = ("what", "how", "why", "when", "where", "which", "can", "is", "are", "do", "does")

SHORT_MAX = 10
LONG_MIN = 30


def _classify_length(n: int) -> str:
    if n < SHORT_MAX:
        return "short"
    if n < LONG_MIN:
        return "medium"
    return "long"


def _is_question(query: str, english_ratio: float) -> bool:
    q = query.rstrip("？?。. 　\t")
    if english_ratio > 0.5:
        first = q.split(maxsplit=1)[0].lower() if q else ""
        return first in QUESTION_WORD_EN
    return any(q.endswith(suf) for suf in QUESTION_SUFFIX_ZH)


def analyze_query(query: str) -> dict[str, Any]:
    """返回 query 特征 dict。

    >>> r = analyze_query("什么是 BLAST")
    >>> r["length_bucket"]
    'short'
    >>> r["tech_terms"]
    ['BLAST']
    >>> r["is_question"]
    True
    >>> r2 = analyze_query("Broussonetia papyrifera 耐镉基因 BpMYB1 的功能")
    >>> r2["has_species_name"]
    True
    >>> r2["english_proper_nouns"]
    ['BpMYB1']
    >>> r3 = analyze_query("BLASTX 与 BLASTP 在核酸和蛋白质比对上有什么区别？e-value 阈值怎么设？")
    >>> r3["length_bucket"]
    'long'
    >>> r3["english_proper_nouns"][0] in {"BLASTX", "BLASTP"}
    True
    """
    if not query:
        query = ""

    length = len(query)
    english_chars = sum(1 for c in query if c.isascii() and c.isalpha())
    alpha_chars = sum(1 for c in query if c.isalpha())
    english_ratio = english_chars / alpha_chars if alpha_chars else 0.0

    proper_nouns = list(dict.fromkeys(PROPER_NOUN_RE.findall(query)))
    tech_terms = [t for t in proper_nouns if t.upper() in {x.upper() for x in KNOWN_TECH_TERMS}]

    has_species = bool(SPECIES_RE.search(query))
    is_q = _is_question(query, english_ratio)

    return {
        "length": length,
        "length_bucket": _classify_length(length),
        "english_ratio": round(english_ratio, 4),
        "english_proper_nouns": proper_nouns,
        "tech_terms": tech_terms,
        "has_species_name": has_species,
        "is_question": is_q,
    }


def should_use_hybrid(features: dict[str, Any], config: dict[str, Any]) -> bool:
    """根据 query 特征 + tuning 配置决定是否启用 hybrid 检索。

    规则（按优先级，第一个命中即返回）：
      1. length_bucket == "short" → False（短 query BM25 太稀疏）
      2. length_bucket == "long" → True
      3. has_species_name → True
      4. english_proper_nouns 数 ≥ 阈值 → True
      5. tech_terms 数 ≥ 阈值 → True
      6. 默认（medium 长度无上述特征）→ 按 medium bucket 配置
    """
    bucket = features.get("length_bucket", "medium")
    qf = config.get("query_features", {})

    if bucket == "short":
        bucket_cfg = qf.get("length_buckets", {}).get("short", {})
        return bucket_cfg.get("use_hybrid", False)

    if features.get("has_species_name"):
        spec_cfg = qf.get("species_name", {})
        if "use_hybrid" in spec_cfg:
            return spec_cfg["use_hybrid"]

    pn_cfg = qf.get("english_proper_nouns", {})
    if pn_cfg and len(features.get("english_proper_nouns", [])) >= pn_cfg.get("min_count", 2):
        return pn_cfg.get("use_hybrid", True)

    tt_cfg = qf.get("tech_terms", {})
    if tt_cfg and len(features.get("tech_terms", [])) >= tt_cfg.get("min_count", 1):
        return tt_cfg.get("use_hybrid", True)

    bucket_cfg = qf.get("length_buckets", {}).get(bucket, {})
    return bucket_cfg.get("use_hybrid", True)


def should_use_rerank(features: dict[str, Any], config: dict[str, Any]) -> bool:
    """根据 query 特征决定是否启用 rerank。"""
    bucket = features.get("length_bucket", "medium")
    qf = config.get("query_features", {})
    bucket_cfg = qf.get("length_buckets", {}).get(bucket, {})
    return bucket_cfg.get("use_rerank", False)


if __name__ == "__main__":
    import json
    import doctest

    doctest.testmod(verbose=True)

    print("\n--- 演示 ---")
    samples = [
        "什么是 BLAST",
        "BLASTX 与 BLASTP 在核酸和蛋白质比对上有什么区别？e-value 阈值怎么设？",
        "Broussonetia papyrifera 耐镉基因 BpMYB1 的功能",
        "paper mulberry cadmium stress",
    ]
    for q in samples:
        f = analyze_query(q)
        print(json.dumps(f, ensure_ascii=False))
