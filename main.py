#!/usr/bin/env python3
"""医保三账比对引擎 - 主入口脚本

可以直接运行: python main.py --his ... --insurance ... --selfpay ...

或者安装后作为命令使用:
    pip install -e .
    reconcile --his ... --insurance ... --selfpay ...
"""
import sys
import os

# 将 src 目录添加到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.runner import main

if __name__ == "__main__":
    main()