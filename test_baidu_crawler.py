#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
百度爬虫功能测试脚本
用于验证百度搜索爬虫的URL处理逻辑是否正常工作
"""

import sys
import os

# 添加当前目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import baidu_search, log_message
from datetime import datetime

def test_baidu_crawler():
    """测试百度爬虫功能"""
    print(f"\n=== 百度爬虫功能测试 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===")
    
    # 测试关键词列表（包含中文和英文）
    test_keywords = [
        "人工智能",  # 中文关键词
        "python programming",  # 英文关键词
        "数据分析工具"   # 另一个中文关键词
    ]
    
    for keyword in test_keywords:
        print(f"\n[测试] 搜索关键词: {keyword}")
        try:
            # 调用百度搜索函数
            results = baidu_search(keyword)
            
            print(f"搜索完成，返回结果数量: {len(results)}")
            
            # 分析结果
            valid_urls_count = 0
            invalid_urls_count = 0
            
            for i, result in enumerate(results[:3]):  # 只显示前3个结果的详细信息
                print(f"\n结果 #{i+1}:")
                print(f"  标题: {result['title']}")
                
                # 检查URL是否有效
                url = result.get('url', '')
                if url and url.startswith('http') and not url.startswith('https://www.baidu.com'):
                    print(f"  URL: {url}")
                    valid_urls_count += 1
                else:
                    print(f"  URL: [无效或百度链接]")
                    invalid_urls_count += 1
                
                print(f"  摘要: {result.get('summary', '')[:100]}..." if len(result.get('summary', '')) > 100 else f"  摘要: {result.get('summary', '')}")
            
            # 打印统计信息
            print(f"\n[统计] 关键词 '{keyword}':")
            print(f"  有效URL: {valid_urls_count}")
            print(f"  无效URL: {invalid_urls_count}")
            print(f"  总结果数: {len(results)}")
            
        except Exception as e:
            print(f"[错误] 处理关键词 '{keyword}' 时出错: {str(e)}")
    
    print(f"\n=== 测试完成 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===")

if __name__ == "__main__":
    # 修改日志函数以便在控制台显示
    original_log_message = log_message
    
    def console_log_message(message, level="INFO"):
        """将日志输出到控制台"""
        if level == "ERROR":
            print(f"[ERROR] {message}")
        elif level == "WARNING":
            print(f"[WARNING] {message}")
        else:
            print(f"[INFO] {message}")
        # 也调用原始的日志函数
        original_log_message(message, level)
    
    # 替换日志函数
    import app
    app.log_message = console_log_message
    
    # 运行测试
    test_baidu_crawler()