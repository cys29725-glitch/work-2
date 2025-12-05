import sqlite3
from datetime import datetime

# 测试关键词
keyword = '四川农业大学'
print(f"测试保存多条{keyword}相关数据...")

# 创建10条测试数据
data_list = []
for i in range(1, 11):
    save_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data_list.append({
        'title': f'{keyword}测试标题{i}',
        'summary': f'这是关于{keyword}的测试摘要{i}',
        'url': f'https://example.com/test{i}',
        'source': 'baidu',
        'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'save_time': save_time
    })

# 连接数据库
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
print("表结构准备完成")

# 插入数据
for data in data_list:
    try:
        cursor.execute('''
        INSERT INTO crawl_data (keyword, title, summary, url, source, crawl_time, save_time, raw_data)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (keyword, data['title'], data['summary'], data['url'], 
              data['source'], data['crawl_time'], data['save_time'], f'raw data {data["title"]}'))
        print(f"插入成功: {data['title']}")
    except Exception as e:
        print(f"插入失败: {str(e)}")

conn.commit()

# 查询验证
cursor.execute("SELECT COUNT(*) FROM crawl_data WHERE keyword = ?", (keyword,))
count = cursor.fetchone()[0]
print(f"\n数据库中共有{count}条{keyword}相关数据")

# 显示所有数据
cursor.execute("SELECT title, url FROM crawl_data WHERE keyword = ?", (keyword,))
results = cursor.fetchall()
print("\n所有保存的数据:")
for i, (title, url) in enumerate(results, 1):
    print(f"{i}. {title} - {url}")

conn.close()
print("\n测试完成！")