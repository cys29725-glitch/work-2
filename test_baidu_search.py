# 测试app.py中的baidu_search函数
import sys
import os
from datetime import datetime

# 添加当前目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 测试关键词
keyword = '四川农业大学'
print(f"测试baidu_search函数 - 关键词: {keyword}")

try:
    # 导入baidu_search函数
    from app import baidu_search
    print("成功导入baidu_search函数")
    
    # 调用baidu_search函数
    print("调用baidu_search函数获取搜索结果...")
    results = baidu_search(keyword)
    
    # 验证结果数量
    print(f"\n获取到{len(results)}条搜索结果")
    
    # 显示前3条结果详情
    print("\n前3条搜索结果详情:")
    for i, result in enumerate(results[:3], 1):
        print(f"\n结果{i}:")
        print(f"标题: {result.get('title', '无')}")
        print(f"URL: {result.get('url', '无')}")
        print(f"摘要: {result.get('summary', '无')[:100]}..." if result.get('summary') else "摘要: 无")
        print(f"来源: {result.get('source', '无')}")
    
    # 保存到数据库
    print("\n将搜索结果保存到数据库...")
    import sqlite3
    conn = sqlite3.connect('crawler.db')
    cursor = conn.cursor()
    
    # 重新创建表（清空现有数据）
    cursor.execute('DROP TABLE IF EXISTS crawl_data')
    cursor.execute('''
    CREATE TABLE crawl_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        keyword TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT,
        url TEXT,
        source TEXT,
        crawl_time TEXT,
        save_time TEXT NOT NULL,
        raw_data TEXT
    )
    ''')
    print("表结构已重置")
    
    # 插入数据
    success_count = 0
    for result in results:
        try:
            save_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            cursor.execute('''
            INSERT INTO crawl_data (keyword, title, summary, url, source, crawl_time, save_time, raw_data)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (keyword, result.get('title', ''), result.get('summary', ''), 
                  result.get('url', ''), result.get('source', 'baidu'), 
                  datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 
                  save_time, str(result)))
            success_count += 1
        except Exception as e:
            print(f"插入失败: {str(e)}")
    
    conn.commit()
    print(f"成功保存{success_count}条数据到数据库")
    
    # 查询验证
    cursor.execute("SELECT COUNT(*) FROM crawl_data WHERE keyword = ?", (keyword,))
    count = cursor.fetchone()[0]
    print(f"数据库中共有{count}条{keyword}相关数据")
    
    conn.close()
    
    print("\n测试成功完成！")
    
except ImportError as e:
    print(f"导入错误: {str(e)}")
except Exception as e:
    print(f"测试过程中出现错误: {str(e)}")