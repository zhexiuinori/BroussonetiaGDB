# 基因组学术语表

## 基本概念

### 基因组 (Genome)
一个生物体所包含的全部遗传信息（DNA序列）。构树的基因组大小约为330 Mb（百万碱基对）。

### 基因 (Gene)
基因组中编码功能性产物（蛋白质或RNA）的DNA片段。每个基因有特定的染色体位置、起始和终止坐标。

### CDS (Coding Sequence)
编码序列，基因中实际编码蛋白质氨基酸序列的DNA片段。不包括5'UTR和3'UTR等非翻译区。

### 外显子 (Exon)
基因中出现在成熟mRNA中的序列，包含编码蛋白质的信息。

### 内含子 (Intron)
基因中在RNA剪接过程中被移除的序列，不参与蛋白质编码。

### 启动子 (Promoter)
基因上游调控区域，包含RNA聚合酶结合位点和其他调控元件，控制基因的转录起始。

### 转录组 (Transcriptome)
特定条件下细胞中所有转录产物的集合，包括mRNA和非编码RNA。

### 蛋白质组 (Proteome)
一个生物体或细胞在特定条件下表达的所有蛋白质的集合。

## 序列分析术语

### BLAST (Basic Local Alignment Search Tool)
基本局部比对搜索工具，用于在数据库中查找与查询序列相似的序列。

### E-value (Expectation value)
期望值，表示在随机情况下找到同等或更好比对结果的期望次数。E-value越小，比对结果越显著。

### Identity (序列一致性/相似度)
两条序列在比对区域中相同位置的比例，以百分比表示。

### Coverage (覆盖度)
比对覆盖查询序列长度的比例。

### Bit Score (比特得分)
标准化的比对得分，可以跨不同搜索进行比较。

### Alignment (比对)
将两条或多条序列进行对比排列，找出相似区域的过程。

### Multiple Sequence Alignment (多序列比对)
三条或更多序列的同时比对，用于分析序列间的进化关系。

## 分子标记术语

### SSR (Simple Sequence Repeat)
简单序列重复，也称微卫星标记。由1-6个核苷酸组成的短序列串联重复。

### SNP (Single Nucleotide Polymorphism)
单核苷酸多态性，基因组中单个碱基的变异。

### InDel (Insertion/Deletion)
插入/缺失变异，基因组中短片段的插入或缺失。

### PCR (Polymerase Chain Reaction)
聚合酶链式反应，体外扩增特定DNA片段的技术。

### Primer (引物)
与目标DNA序列互补的短单链DNA，用于起始PCR扩增。

### Genotyping (基因分型)
通过分子标记检测个体间遗传差异的过程。

### Transferability (可转移性)
在一个物种中开发的分子标记能够用于近缘物种的能力。

## 基因组结构术语

### Chromosome (染色体)
DNA和蛋白质组成的线状结构，是基因组的组织单位。构属植物的染色体数目为2n=26。

### Scaffold (支架)
基因组组装中由read拼接而成的较长的DNA序列片段。

### Contig (重叠群)
由测序read拼接而成的连续DNA序列。

### Hi-C
一种基于染色体构象捕获的高通量测序技术，用于研究基因组三维结构和辅助基因组组装到染色体水平。

### Synteny (共线性)
不同物种间基因在染色体上排列顺序的保守性。共线性分析可以揭示物种间的进化关系。

### Collinearity (同线性)
与synteny类似，指不同物种间基因顺序的保守性。

### Collinear block (共线性区块)
在两个或多个基因组间具有保守基因顺序的染色体区域。

## 基因表达术语

### Differential Expression (差异表达)
不同条件（组织、时期、处理）下基因表达水平的显著差异。

### DEG (Differentially Expressed Gene)
差异表达基因，在不同条件下表达量有显著差异的基因。

### Up-regulated (上调)
基因在实验组中的表达量显著高于对照组。

### Down-regulated (下调)
基因在实验组中的表达量显著低于对照组。

### Fold Change (倍数变化)
实验组与对照组基因表达量的比值。

### FDR (False Discovery Rate)
错误发现率，多重检验校正后的p值，用于控制假阳性率。

### TPM/FPKM/RPKM
基因表达量的标准化指标：
- TPM：Transcripts Per Million
- FPKM：Fragments Per Kilobase Million
- RPKM：Reads Per Kilobase Million

## 进化与系统发育术语

### Phylogenetic tree (系统发育树)
展示物种或基因间进化关系的树状图。

### Ortholog (直系同源基因)
不同物种中由共同祖先基因分化而来的同源基因，通常具有相同功能。

### Paralog (旁系同源基因)
同一物种中由基因复制产生的同源基因，功能可能分化。

### Homolog (同源基因)
具有共同祖先的基因，包括直系同源和旁系同源。

### Ka/Ks ratio
非同义替换率(Ka)与同义替换率(Ks)的比值，用于判断基因是否受到选择压力：
- Ka/Ks < 1：纯化选择（功能保守）
- Ka/Ks = 1：中性进化
- Ka/Ks > 1：正选择（功能分化）

## 数据库相关术语

### GFF/GTF (General Feature Format / Gene Transfer Format)
基因组注释文件格式，记录基因、外显子、CDS等特征在基因组上的位置信息。

### FASTA
生物序列存储格式，以">"开头的描述行后跟序列行。

### FASTQ
高通量测序数据格式，包含序列和质量信息。

### BED (Browser Extensible Data)
基因组区间数据格式，用于记录基因组上的区域信息。

### VCF (Variant Call Format)
变异信息格式，记录SNP、InDel等变异信息。
