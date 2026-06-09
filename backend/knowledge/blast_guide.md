# BLAST 序列比对使用指南

## 什么是 BLAST？

BLAST（Basic Local Alignment Search Tool）是生物信息学中最常用的序列相似性搜索工具。它可以将用户提交的核苷酸或蛋白质序列与数据库中的序列进行比对，找到相似的序列。

## BLAST 的类型

### BLASTN
- 核苷酸序列 vs 核苷酸数据库
- 适用于DNA/RNA序列的比对
- 本数据库支持BLASTN

### BLASTP
- 蛋白质序列 vs 蛋白质数据库
- 适用于蛋白质序列的比对
- 本数据库支持BLASTP

### BLASTX
- 核苷酸序列翻译后 vs 蛋白质数据库
- 适用于未知DNA序列的功能注释

### TBLASTN
- 蛋白质序列 vs 核苷酸数据库（翻译后搜索）
- 适用于寻找编码区

## 在本数据库中使用 BLAST

### 数据库选择
本数据库为三种构属植物各提供了三个BLAST数据库：

1. **基因组数据库 (genome)**
   - 构树：Bpap_genome
   - 藤构：Bkae_genome
   - 小构树：Bmon_genome
   - 适用于：查找序列在基因组中的位置

2. **CDS数据库 (cds)**
   - 构树：Bpap_cds
   - 藤构：Bkae_cds
   - 小构树：Bmon_cds
   - 适用于：查找编码序列的同源基因

3. **蛋白质数据库 (protein)**
   - 构树：Bpap_protein
   - 藤构：Bkae_protein
   - 小构树：Bmon_protein
   - 适用于：蛋白质功能注释

### 序列格式
支持以下输入格式：

1. **纯序列格式**
   ```
   ATCGATCGATCGATCGATCG
   ```

2. **FASTA格式**
   ```
   >gene001
   ATCGATCGATCGATCGATCGATCGATCG
   ```

3. **多行FASTA格式**
   ```
   >query_sequence
   ATGCGTACGTAGCTAGCTAGCTAGCTACG
   ATCGATCGATCGATCGATCGATCGATCG
   ```

### 参数说明

#### E-value（期望值）
- 默认值：1e-5
- 含义：比对结果由于随机因素造成的期望次数
- 建议设置：
  - 短序列（<100bp）：1e-3 到 1e-5
  - 中等序列（100-1000bp）：1e-5 到 1e-10
  - 长序列（>1000bp）：1e-10 到 1e-20
  - 低复杂度/重复序列：1e-1 到 1e-3

#### 最大结果数 (max_hits)
- 默认值：50
- 建议设置：
  - 初步搜索：20-50
  - 全面搜索：100-500
  - 重复序列搜索：100-200

### 结果解读

#### 关键指标
1. **Identity（相似度/一致性）**
   - 比对区域中相同碱基/氨基酸的百分比
   - >95%：高度同源，可能是同一基因
   - 80-95%：同源基因，可能是旁系同源
   - 50-80%：远缘同源
   - <50%：同源性较低

2. **E-value（期望值）**
   - 越小越显著
   - <1e-50：非常显著
   - <1e-10：显著
   - <1e-5：可能显著
   - >1e-5：不太显著

3. **Bit Score（比特得分）**
   - 越高越好
   - 综合反映了比对的质量

4. **Coverage（覆盖度）**
   - 比对覆盖查询序列的比例
   - 高覆盖度+高相似度=最佳匹配

### 常见问题

**Q: 为什么BLAST结果很多？**
A: 如果查询序列是重复序列（如端粒重复、转座子），会在基因组中找到大量匹配。可以尝试提高E-value阈值或限制结果数量。

**Q: 如何判断最佳匹配？**
A: 综合考虑Identity、E-value、Bit Score和Coverage。通常Identity最高且E-value最小的结果是最佳匹配。

**Q: 不同数据库的BLAST结果为什么不同？**
A: 基因组数据库包含所有序列（包括非编码区），CDS数据库只包含编码序列，蛋白质数据库是翻译后的蛋白质序列。选择合适的数据库取决于研究目的。

**Q: 核苷酸序列应该用哪个数据库？**
A: 如果想找基因组位置，用genome数据库；如果想找同源基因，用CDS数据库；如果想做功能注释，可以翻译后用protein数据库。
