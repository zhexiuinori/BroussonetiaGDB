"""pytest 配置：让 tests/ 能 import 上级目录的 genome_skills。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
