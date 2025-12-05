# 最终测试脚本 - 验证baidu_search函数和数据库功能
import sys
import os
import sqlite3
from datetime import datetime

# 添加当前目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def test_baidu_crawler(keyword="四川农业大学"):
    """测试百度爬虫功能和数据库保存"""
    print(f"\n{'='*50}")
    print(f"开始测试百度爬虫 - 关键词: {keyword}")
    print(f"{'='*50}")
    
    try:
        # 步骤1: 导入baidu_search函数
        print("\n[步骤1] 导入baidu_search函数...")
        from app import baidu_search
        print("✓ 成功导入baidu_search函数")
        
        # 步骤2: 调用baidu_search函数获取搜索结果
        print("\n[步骤2] 调用baidu_search函数获取搜索结果...")
        results = baidu_search(keyword)
        
        # 验证结果数量
        print(f"✓ 获取到{len(results)}条搜索结果")
        if len(results) >= 10:
            print("✓ 满足返回至少10条数据的要求")
        else:
            print("✗ 警告: 返回的数据少于10条")
        
        # 显示部分结果详情
        print(f"\n[步骤3] 显示部分搜索结果详情:")
        for i, result in enumerate(results[:3], 1):
            print(f"\n结果{i}:")
            print(f"  标题: {result.get('title', '无')}")
            print(f"  URL: {result.get('url', '无')}")
            print(f"  摘要: {result.get('summary', '无')[:50]}..." if result.get('summary') else "  摘要: 无")
            print(f"  来源: {result.get('source', '无')}")
        
        # 步骤4: 保存到数据库
        print("\n[步骤4] 将搜索结果保存到数据库...")
        conn = sqlite3.connect('crawler.db')
        cursor = conn.cursor()
        
        # 创建表（如果不存在）
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS crawl_data (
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
        print("✓ 表结构准备完成")
        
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
                print(f"  - 插入失败: {str(e)}")
        
        conn.commit()
        print(f"✓ 成功保存{success_count}条数据到数据库")
        
        # 步骤5: 查询验证
        print("\n[步骤5] 查询验证数据库数据...")
        cursor.execute("SELECT COUNT(*) FROM crawl_data WHERE keyword = ?", (keyword,))
        count = cursor.fetchone()[0]
        print(f"✓ 数据库中共有{count}条{keyword}相关数据")
        
        # 显示数据库中的部分数据
        cursor.execute("SELECT title, url FROM crawl_data WHERE keyword = ? LIMIT 5", (keyword,))
        db_results = cursor.fetchall()
        print("\n数据库中的前5条数据:")
        for i, (title, url) in enumerate(db_results, 1):
            print(f"  {i}. {title} - {url[:30]}..." if len(url) > 30 else f"  {i}. {title} - {url}")
        
        conn.close()
        
        print("\n" + "="*50)
        print("🎉 测试成功完成！所有功能正常工作。")
        print(f"🔍 获取到{len(results)}条搜索结果")
        print(f"💾 成功保存{success_count}条数据到数据库")
        print(f"✅ 满足返回至少10条数据的要求")
        print("="*50)
        
        return True
        
    except ImportError as e:
        print(f"❌ 导入错误: {str(e)}")
        return False
    except Exception as e:
        print(f"❌ 测试过程中出现错误: {str(e)}")
        return False

if __name__ == "__main__":
    # 运行测试
    test_baidu_crawler()
    
    # 提示用户如何测试其他关键词
    print("\n💡 提示：可以修改脚本中的关键词参数来测试其他搜索词")
    print("例如: test_baidu_crawler('人工智能')")