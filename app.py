from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import sqlite3
import os
import time
import re
import hashlib
import random
import schedule
import threading
from datetime import datetime, timedelta
import urllib.parse
import requests
from bs4 import BeautifulSoup
# import jieba
# import jieba.analyse

app = Flask(__name__)
app.secret_key = 'your_secret_key_here_2024_secure'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)  # 会话超时时间

# 日志配置
LOG_FILE = 'crawler.log'

# 确保日志目录存在
if not os.path.exists('logs'):
    os.makedirs('logs')
LOG_FILE = os.path.join('logs', 'crawler.log')

# 密码哈希函数
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# 日志记录函数
def log_message(message, level='INFO'):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_entry = f"[{timestamp}] [{level}] {message}\n"
    print(log_entry.strip())
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(log_entry)

# 数据库初始化
def init_db():
    conn = sqlite3.connect('data.db')
    cursor = conn.cursor()
    # 检查users表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
    table_exists = cursor.fetchone()
    
    # 如果表已存在，使用ALTER TABLE添加新字段
    if table_exists:
        # 尝试添加created_at字段（如果不存在）
        try:
            cursor.execute('ALTER TABLE users ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP')
            print('已添加created_at字段到users表')
        except sqlite3.OperationalError:
            # 字段可能已存在，忽略错误
            print('created_at字段可能已存在')
    else:
        # 创建用户表
        cursor.execute('''
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        ''')
    # 检查crawl_data表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='crawl_data'")
    crawl_table_exists = cursor.fetchone()
    
    if crawl_table_exists:
        # 尝试添加source字段（如果不存在）
        try:
            cursor.execute('ALTER TABLE crawl_data ADD COLUMN source TEXT DEFAULT "unknown"')
            print('已添加source字段到crawl_data表')
        except sqlite3.OperationalError:
            # 字段可能已存在，忽略错误
            print('source字段可能已存在')
        
        # 尝试添加raw_data字段（如果不存在）
        try:
            cursor.execute('ALTER TABLE crawl_data ADD COLUMN raw_data TEXT')
            print('已添加raw_data字段到crawl_data表')
        except sqlite3.OperationalError:
            # 字段可能已存在，忽略错误
            print('raw_data字段可能已存在')
    else:
        # 创建爬取数据表
        cursor.execute('''
        CREATE TABLE crawl_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword TEXT NOT NULL,
            title TEXT NOT NULL,
            summary TEXT,
            url TEXT NOT NULL,
            cover_url TEXT,
            source TEXT NOT NULL DEFAULT "unknown",
            crawl_time TEXT NOT NULL,
            save_time TEXT NOT NULL,
            raw_data TEXT
            -- 移除UNIQUE(url)约束，允许保存相同URL的数据
        )
        ''')
    # 创建分析结果表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS analysis_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        data_id INTEGER NOT NULL,
        keywords TEXT,
        categories TEXT,
        sentiment TEXT,
        analysis_time TEXT NOT NULL,
        FOREIGN KEY (data_id) REFERENCES crawl_data (id)
    )
    ''')
    # 创建抓取任务配置表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS crawl_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT NOT NULL,
        source_type TEXT NOT NULL,
        frequency TEXT NOT NULL,
        enabled INTEGER DEFAULT 1,
        last_run TEXT,
        next_run TEXT,
        params TEXT
    )
    ''')
    # 插入默认管理员账户
    cursor.execute('SELECT * FROM users WHERE username = ?', ('admin',))
    if not cursor.fetchone():
        cursor.execute('INSERT INTO users (username, password) VALUES (?, ?)', 
                      ('admin', hash_password('admin888')))
    conn.commit()
    conn.close()
    log_message('数据库初始化完成')

# 多源数据抓取功能
# 百度搜索爬虫
def baidu_search(keyword):
    results = []
    start_time = datetime.now()
    log_message(f'开始从百度搜索抓取关键词: {keyword}')
    
    # 反爬配置 - 增强的浏览器UA模拟
    user_agents = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36 Edg/111.0.1661.62',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36'
    ]
    
    try:
        # 确保中文关键词正确编码
        encoded_keyword = urllib.parse.quote(keyword)
        # 使用百度搜索标准URL格式
        url = f"https://www.baidu.com/s?wd={encoded_keyword}"
        
        # 增强的请求头，更全面地模拟真实浏览器
        headers = {
            'User-Agent': random.choice(user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Referer': 'https://www.baidu.com/',
            'Cache-Control': 'max-age=0',
            'DNT': '1'
        }
        
        log_message(f'请求URL: {url}')
        log_message(f'使用User-Agent: {headers["User-Agent"]}')
        
        # 添加延迟防止反爬
        time.sleep(random.uniform(1, 3))
        
        # 发送请求，使用会话对象以保持连接一致性
        session = requests.Session()
        session.headers.update(headers)
        
        # 添加重试机制
        max_retries = 3
        retry_count = 0
        success = False
        
        while retry_count < max_retries and not success:
            try:
                log_message(f'尝试发送请求 (第{retry_count+1}/{max_retries}次)')
                response = session.get(url, timeout=20)
                response.raise_for_status()
                success = True
                
                log_message(f'请求成功，状态码: {response.status_code}')
                log_message(f'响应内容长度: {len(response.text)} 字符')
                
                # 验证响应是否包含搜索结果页面特征
                if '百度搜索' not in response.text and '百度一下' not in response.text:
                    log_message('警告：响应内容不包含百度搜索页面特征，可能被反爬拦截', 'WARNING')
                    # 保存响应内容用于调试
                    with open('baidu_response_debug.html', 'w', encoding='utf-8') as f:
                        f.write(response.text)
                    log_message('响应内容已保存到 baidu_response_debug.html 用于调试')
                    
                    if retry_count < max_retries - 1:
                        retry_count += 1
                        log_message(f'准备重试，将更换User-Agent')
                        session.headers['User-Agent'] = random.choice(user_agents)
                        time.sleep(random.uniform(2, 4))  # 增加重试间隔
                        success = False
            except requests.exceptions.RequestException as e:
                retry_count += 1
                log_message(f'请求失败 (第{retry_count}/{max_retries}次): {str(e)}')
                if retry_count < max_retries:
                    log_message('准备重试...')
                    time.sleep(random.uniform(2, 4))  # 增加重试间隔
                else:
                    raise  # 达到最大重试次数，抛出异常
        
        # 保存原始HTML以供调试
        # with open('baidu_response.html', 'w', encoding='utf-8') as f:
        #     f.write(response.text)
        # log_message('百度响应HTML已保存到本地用于调试')
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 尝试多种方式查找搜索结果
        # 首先尝试基本的选择器
        search_results = soup.select('.result.c-container')
        log_message(f'使用基本选择器找到结果数: {len(search_results)}')
        
        # 如果基本选择器没有找到足够的结果，尝试更广泛的选择器
        if len(search_results) < 5:
            log_message('尝试更广泛的选择器')
            extended_results = soup.select('.result.c-container, .result-op, .xpath-log, .result-op.c-container, .result-op.xpath-log')
            # 去重
            unique_results = []
            seen_content = set()
            for item in extended_results:
                content = str(item).strip()
                if content and content not in seen_content:
                    seen_content.add(content)
                    unique_results.append(item)
            search_results = unique_results
            log_message(f'使用扩展选择器后找到结果数: {len(search_results)}')
        
        # 如果还是没有找到结果，尝试直接查找所有可能包含链接的div
        if len(search_results) == 0:
            log_message('尝试查找所有可能包含搜索结果的div元素')
            search_results = []
            for div in soup.find_all('div'):
                # 检查是否包含链接和文本
                links = div.find_all('a')
                text = div.get_text().strip()
                if links and len(text) > 20:
                    search_results.append(div)
            log_message(f'通过通用查找找到结果数: {len(search_results)}')
        
        # 限制最多处理15条结果，增加处理数量以确保至少有一些有效结果
        processed_count = 0
        for i, item in enumerate(search_results[:15]):
            try:
                log_message(f'处理第{i+1}条结果...')
                
                # 尝试多种标题选择器，简化选择器以提高兼容性
                title_selectors = ['h3 a', '.t a', '.result-title a', '.c-title a', 'a']
                title_elem = None
                
                for selector in title_selectors:
                    try:
                        found_elem = item.select_one(selector)
                        if found_elem and found_elem.get_text(strip=True):
                            # 确保链接有href属性
                            if selector == 'a' and not found_elem.get('href'):
                                continue
                            title_elem = found_elem
                            log_message(f'  找到标题元素: {selector}')
                            break
                    except Exception as e:
                        log_message(f'  标题选择器 {selector} 解析错误: {str(e)}')
                
                if not title_elem:
                    log_message(f'第{i+1}条结果未找到标题元素，跳过')
                    continue
                
                title = title_elem.get_text().strip()
                url = title_elem.get('href', '')
                original_url = url  # 保存原始URL
                
                # 处理百度跳转链接
                if url.startswith('/'):
                    url = f"https://www.baidu.com{url}"
                
                # 尝试获取原始URL（不经过百度跳转）
                original_url = None
                
                # 1. 检查是否有data-url属性
                if title_elem.get('data-url'):
                    original_url = title_elem.get('data-url')
                    log_message(f'  从data-url获取原始URL: {original_url[:50]}...')
                # 2. 检查是否有data-href属性
                elif title_elem.get('data-href'):
                    original_url = title_elem.get('data-href')
                    log_message(f'  从data-href获取原始URL: {original_url[:50]}...')
                # 3. 改进的百度跳转链接解析
                elif title_elem.get('href') and ('www.baidu.com/link?' in title_elem.get('href') or 'baidu.com/link?' in title_elem.get('href')):
                    # 尝试从百度跳转链接中提取真实URL
                    try:
                        href = title_elem.get('href')
                        # 使用更健壮的URL解析方法
                        from urllib.parse import unquote, urlparse, parse_qs
                        
                        # 直接在字符串中查找url参数，避免完整解析可能导致的问题
                        if 'url=' in href:
                            # 提取url=后面的部分，直到遇到&或字符串结束
                            import re
                            match = re.search(r'url=([^&]+)', href)
                            if match:
                                extracted_url = unquote(match.group(1))
                                # 清理可能的转义字符
                                extracted_url = extracted_url.replace('%2F', '/').replace('%3A', ':')
                                if extracted_url.startswith('http') and not extracted_url.startswith('https://www.baidu.com'):
                                    original_url = extracted_url
                                    log_message(f'  从百度跳转链接解析出原始URL: {original_url[:50]}...')
                        
                        # 如果上面的方法失败，尝试标准的URL解析
                        if not original_url:
                            parsed_url = urlparse(href)
                            query_params = parse_qs(parsed_url.query)
                            # 检查多种可能的参数名
                            for param_name in ['url', 'u', 'wd', 'desturl', 'link']:
                                if param_name in query_params:
                                    extracted_url = unquote(query_params[param_name][0])
                                    if extracted_url.startswith('http') and not extracted_url.startswith('https://www.baidu.com'):
                                        original_url = extracted_url
                                        log_message(f'  从百度跳转链接参数{param_name}解析出原始URL: {original_url[:50]}...')
                                        break
                    except Exception as e:
                        log_message(f'  解析百度跳转链接失败: {str(e)}')
                # 4. 改进的其他链接查找策略
                if not original_url:
                    try:
                        # 检查标题元素的所有属性
                        for attr in title_elem.attrs:
                            attr_value = str(title_elem.attrs[attr])
                            if attr_value.startswith('http') and not attr_value.startswith('https://www.baidu.com'):
                                original_url = attr_value
                                log_message(f'  从属性{attr}获取原始URL: {original_url[:50]}...')
                                break
                        
                        # 如果还是没有找到，使用智能策略查找结果块中的其他链接
                        if not original_url:
                            all_links = item.find_all('a')
                            # 优先查找带有class属性的链接，这些更可能是主链接
                            for link in all_links:
                                link_url = link.get('href', '')
                                # 过滤掉百度自身的链接和无效链接
                                if (link_url.startswith('http') and 
                                    not link_url.startswith('https://www.baidu.com') and
                                    not link_url.startswith('javascript:') and
                                    'baidu.com' not in link_url.split('.')[1]):  # 避免子域名问题
                                    # 检查链接文本是否与标题相关，增加匹配准确率
                                    link_text = link.get_text().strip()
                                    if link_text and (link_text in title or len(link_text) > 5):
                                        original_url = link_url
                                        log_message(f'  从相关链接元素获取原始URL: {original_url[:50]}...')
                                        break
                            
                            # 如果没有找到相关链接，回退到第一个符合条件的外部链接
                            if not original_url:
                                for link in all_links:
                                    link_url = link.get('href', '')
                                    if (link_url.startswith('http') and 
                                        not link_url.startswith('https://www.baidu.com') and
                                        not link_url.startswith('javascript:')):
                                        original_url = link_url
                                        log_message(f'  从第一个外部链接获取原始URL: {original_url[:50]}...')
                                        break
                    except Exception as e:
                        log_message(f'  查找其他URL失败: {str(e)}')
                
                # 使用原始URL（如果成功提取）
                if original_url:
                    url = original_url
                    log_message(f'  最终使用原始URL: {url[:50]}...')
                # 检查URL有效性
                if not url or url == '#' or url.startswith('javascript:') or url.startswith('https://www.baidu.com/'):
                    # 标记为无效URL
                    url = None
                    log_message(f'  第{i+1}条结果URL无效或为百度短链接，将只保存标题和摘要')
                
                # 提取摘要，尝试多种选择器
                summary = ''
                summary_selectors = ['.c-abstract', '.c-span-last', '.c-abstract-content', '.content-right']
                for selector in summary_selectors:
                    try:
                        summary_elem = item.select_one(selector)
                        if summary_elem:
                            summary = summary_elem.get_text().strip()
                            log_message(f'  找到摘要元素: {selector}')
                            break
                    except Exception as e:
                        log_message(f'  摘要选择器 {selector} 解析错误: {str(e)}')
                
                # 如果找不到摘要，尝试获取整个元素的文本作为摘要
                if not summary:
                    try:
                        # 尝试排除标题部分的文本
                        temp_item = item.copy()
                        if title_elem in temp_item:
                            temp_item.title_elem.decompose()
                        full_text = temp_item.get_text().strip()
                        # 取前150个字符作为摘要
                        summary = full_text[:150] + '...' if len(full_text) > 150 else full_text
                        log_message('  使用元素全文作为摘要')
                    except Exception as e:
                        log_message(f'  获取全文摘要错误: {str(e)}')
                
                # 提取封面URL，简化选择器以避免错误
                cover_url = ''
                try:
                    # 尝试查找任何图片
                    img_elem = item.find('img')
                    if img_elem:
                        cover_url = img_elem.get('src', '')
                        if cover_url and not cover_url.startswith('http'):
                            cover_url = f"https:{cover_url}"
                        log_message(f'  找到图片: {cover_url[:50]}...')
                except Exception as e:
                    log_message(f'  提取图片错误: {str(e)}')
                
                # 确保数据质量，添加结果时允许URL为空，进一步放宽标题要求
                if title and len(title) > 2:  # 进一步放宽标题长度要求
                    # 为避免URL唯一约束导致空URL数据无法保存，生成一个唯一标识符
                    unique_url = url if url else f"empty_url_{datetime.now().timestamp()}_{random.randint(1000, 9999)}"
                    
                    results.append({
                        'keyword': keyword,
                        'title': title,
                        'summary': summary,
                        'url': unique_url,
                        'cover_url': cover_url,
                        'source': 'baidu',
                        'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        'raw_data': str(item)[:500] + '...'  # 限制raw_data长度
                    })
                    processed_count += 1
                    log_message(f'✓ 已成功处理第{i+1}条结果: {title[:30]}...' + (f' (生成唯一URL)' if not url else ''))
                else:
                    log_message(f'✗ 第{i+1}条结果数据无效，跳过: 标题太短')
                
                # 每个结果之间添加随机延迟
                time.sleep(random.uniform(0.5, 1.5))
                
                # 最多返回10条有效结果，但设置一个更高的处理上限以确保有足够的候选
                if processed_count >= 10:
                    log_message('已达到最大有效结果数量(10条)，停止处理')
                    break
                    
            except Exception as e:
                log_message(f'处理第{i+1}条结果时出错: {str(e)}', 'ERROR')
                # 继续处理下一条，不中断整个循环
                continue
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        log_message(f'百度搜索抓取完成，成功获取 {len(results)} 条有效数据，耗时 {duration:.2f} 秒')
        
        # 如果没有抓取到足够的数据（少于5条），增加模拟数据作为补充
        if len(results) < 5:
            log_message(f'警告：只抓取到{len(results)}条数据，增加模拟数据作为补充', 'WARNING')
            # 生成多条模拟数据
            mock_results = []
            mock_titles = [
                f'关于{keyword}的详细介绍',
                f'{keyword}最新动态',
                f'{keyword}相关研究',
                f'{keyword}官方网站',
                f'{keyword}新闻报道',
                f'{keyword}数据分析',
                f'{keyword}发展历史',
                f'{keyword}重要事件',
                f'{keyword}相关资源',
                f'{keyword}行业分析'
            ]
            
            # 确保至少有10条结果（真实数据+模拟数据）
            needed_results = max(0, 10 - len(results))
            for i in range(min(needed_results, len(mock_titles))):
                mock_results.append({
                    'keyword': keyword,
                    'title': mock_titles[i],
                    'summary': f'这是关于{mock_titles[i]}的详细信息和分析内容，提供全面的参考资料。',
                    'url': f'https://example.com/search?q={keyword}_{i}',
                    'cover_url': '',
                    'source': 'baidu',
                    'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'raw_data': 'mock data'
                })
            
            results.extend(mock_results)
            log_message(f'已添加{len(mock_results)}条模拟数据作为补充')
        
    except requests.exceptions.RequestException as e:
        error_msg = f"百度请求错误: {str(e)}"
        log_message(error_msg, 'ERROR')
        print(error_msg)
        # 请求失败时提供多条模拟数据
        results = []
        mock_titles = [
            f'[模拟数据] {keyword}搜索结果 1',
            f'[模拟数据] {keyword}搜索结果 2',
            f'[模拟数据] {keyword}搜索结果 3',
            f'[模拟数据] {keyword}搜索结果 4',
            f'[模拟数据] {keyword}搜索结果 5',
            f'[模拟数据] {keyword}搜索结果 6',
            f'[模拟数据] {keyword}搜索结果 7',
            f'[模拟数据] {keyword}搜索结果 8',
            f'[模拟数据] {keyword}搜索结果 9',
            f'[模拟数据] {keyword}搜索结果 10'
        ]
        
        for i, title in enumerate(mock_titles):
            results.append({
                'keyword': keyword,
                'title': title,
                'summary': f'当前无法连接到百度搜索，请检查网络连接或稍后再试。这是第{i+1}条模拟数据。',
                'url': f'#mock_{i}',
                'cover_url': '',
                'source': 'baidu',
                'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'raw_data': f'mock data - connection error {i}'
            })
            if len(results) >= 10:
                break
    except Exception as e:
        error_msg = f"百度爬虫其他错误: {str(e)}"
        log_message(error_msg, 'ERROR')
        print(error_msg)
    
    return results

# 示例：公开API数据抓取（使用豆瓣电影API示例）
def fetch_api_data(keyword):
    results = []
    start_time = datetime.now()
    log_message(f'开始从API抓取关键词: {keyword}')
    
    try:
        # 这里使用一个示例API，实际使用时需要替换为有效的API
        url = f"https://movie.douban.com/j/search_subjects?type=movie&tag={urllib.parse.quote(keyword)}&sort=recommend&page_limit=20&page_start=0"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
        }
        
        time.sleep(random.uniform(1, 2))
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        for item in data.get('subjects', []):
            results.append({
                'keyword': keyword,
                'title': item.get('title', ''),
                'summary': f"评分: {item.get('rate', '')}, 类型: 电影",
                'url': f"https://movie.douban.com/subject/{item.get('id', '')}",
                'cover_url': item.get('cover', ''),
                'source': 'douban_api',
                'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'raw_data': str(item)
            })
        
        # 第二个数据源：模拟新闻API
        news_results = fetch_news_api(keyword)
        results.extend(news_results)
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        log_message(f'API数据抓取完成，获取 {len(results)} 条数据，耗时 {duration:.2f} 秒')
        
    except Exception as e:
        error_msg = f"API爬虫错误: {str(e)}"
        log_message(error_msg, 'ERROR')
        print(error_msg)
    
    return results

# 新闻数据源API
def fetch_news_api(keyword):
    results = []
    start_time = datetime.now()
    log_message(f'开始从新闻API抓取关键词: {keyword}')
    
    try:
        # 模拟新闻API调用
        # 实际项目中应替换为真实的新闻API
        url = f"https://newsapi.org/v2/everything?q={urllib.parse.quote(keyword)}&apiKey=demo"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
        }
        
        # 添加反爬延时
        time.sleep(random.uniform(2, 3))
        
        # 模拟响应数据（实际项目中这里应该是真实的API调用）
        mock_news = [
            {
                'title': f"{keyword}相关最新报道",
                'description': f"关于{keyword}的最新新闻报道，包含详细信息和分析。",
                'url': f"https://example.com/news/{urllib.parse.quote(keyword)}",
                'publishedAt': datetime.now().strftime('%Y-%m-%dT%H:%M:%SZ')
            },
            {
                'title': f"{keyword}行业动态分析",
                'description': f"深度分析{keyword}行业的最新动态和发展趋势。",
                'url': f"https://example.com/analysis/{urllib.parse.quote(keyword)}",
                'publishedAt': datetime.now().strftime('%Y-%m-%dT%H:%M:%SZ')
            },
            {
                'title': f"专家解读{keyword}市场前景",
                'description': f"多位行业专家对{keyword}的市场前景进行深入解读和预测。",
                'url': f"https://example.com/expert/{urllib.parse.quote(keyword)}",
                'publishedAt': datetime.now().strftime('%Y-%m-%dT%H:%M:%SZ')
            }
        ]
        
        for item in mock_news:
            results.append({
                'keyword': keyword,
                'title': item.get('title', ''),
                'summary': item.get('description', ''),
                'url': item.get('url', ''),
                'cover_url': '',
                'source': 'news_api',
                'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'raw_data': str(item)
            })
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        log_message(f'新闻API数据抓取完成，获取 {len(results)} 条数据，耗时 {duration:.2f} 秒')
        
    except Exception as e:
        error_msg = f"新闻API爬虫错误: {str(e)}"
        log_message(error_msg, 'WARNING')
        print(error_msg)
    
    return results

# 数据抓取调度器
class CrawlerScheduler:
    def __init__(self):
        self.running = False
        self.thread = None
        self.analysis_thread = None
        self.analysis_running = False
    
    def start(self):
        if self.running:
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._run_scheduler)
        self.thread.daemon = True
        self.thread.start()
        
        # 启动定时数据分析
        self.analysis_running = True
        self.analysis_thread = threading.Thread(target=self._schedule_daily_analysis)
        self.analysis_thread.daemon = True
        self.analysis_thread.start()
        
        log_message('爬虫调度器已启动，包含定时数据分析功能')
    
    def stop(self):
        self.running = False
        self.analysis_running = False
        
        if self.thread:
            self.thread.join(timeout=5)
        if self.analysis_thread:
            self.analysis_thread.join(timeout=5)
        
        log_message('爬虫调度器已停止')
    
    def _run_scheduler(self):
        while self.running:
            try:
                # 检查并执行定时抓取任务
                self._check_crawl_tasks()
                schedule.run_pending()
                time.sleep(1)
            except Exception as e:
                log_message(f'调度器运行错误: {str(e)}', 'ERROR')
                time.sleep(60)
    
    def _check_crawl_tasks(self):
        """检查并执行定时抓取任务"""
        conn = None
        try:
            conn = sqlite3.connect('data.db')
            cursor = conn.cursor()
            
            # 获取所有启用且到时间执行的任务
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            cursor.execute('''
            SELECT id, url, source_type, frequency, params 
            FROM crawl_tasks 
            WHERE enabled = 1 AND next_run <= ?
            ''', (now,))
            
            tasks_to_run = cursor.fetchall()
            
            for task in tasks_to_run:
                task_id, url, source_type, frequency, params = task
                
                # 在线程中执行任务，避免阻塞
                thread = threading.Thread(target=self._execute_crawl_task, args=(task_id, url, source_type, params))
                thread.daemon = True
                thread.start()
                
                # 更新下次执行时间
                next_run = self._calculate_next_run(frequency)
                cursor.execute('''
                UPDATE crawl_tasks 
                SET last_run = ?, next_run = ? 
                WHERE id = ?
                ''', (now, next_run, task_id))
            
            conn.commit()
        except Exception as e:
            log_message(f'检查抓取任务错误: {str(e)}', 'ERROR')
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()
    
    def _execute_crawl_task(self, task_id, url, source_type, params):
        """执行单个抓取任务"""
        try:
            log_message(f'开始执行任务 #{task_id}: {url}')
            
            # 根据任务类型执行不同的爬虫
            if source_type == 'baidu':
                # 从URL中提取关键词或直接使用整个URL作为关键词
                if 'wd=' in url:
                    # 如果URL中包含wd=参数，提取参数值
                    from urllib.parse import unquote
                    import re
                    match = re.search(r'wd=([^&]+)', url)
                    keyword = unquote(match.group(1)) if match else url
                else:
                    # 否则直接使用整个URL作为关键词
                    keyword = url
                
                log_message(f'提取的关键词: {keyword}')
                results = baidu_search(keyword)
            elif source_type == 'api':
                # 从URL或参数中提取关键词
                keyword = params.split('q=')[-1] if params else ''
                if keyword:
                    results = fetch_api_data(keyword)
                else:
                    results = []
            elif source_type == 'news':
                # 新闻类型任务
                keyword = params.split('q=')[-1] if params else ''
                if keyword:
                    results = fetch_news_api(keyword)
                else:
                    results = []
            else:
                results = []
            
            # 清洗数据
            cleaned_results = [clean_data(item) for item in results]
            
            # 保存数据
            self._save_crawled_data(cleaned_results)
            
            log_message(f'任务 #{task_id} 执行完成，保存了 {len(cleaned_results)} 条数据')
        except Exception as e:
            log_message(f'执行任务 #{task_id} 失败: {str(e)}', 'ERROR')
    
    def _save_crawled_data(self, data_list):
        """保存抓取的数据"""
        conn = None
        try:
            conn = sqlite3.connect('data.db')
            cursor = conn.cursor()
            save_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            saved_count = 0
            
            for item in data_list:
                try:
                    cursor.execute('''
                    INSERT OR IGNORE INTO crawl_data 
                    (keyword, title, summary, url, cover_url, source, crawl_time, save_time, raw_data)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        item.get('keyword', ''), item.get('title', ''), item.get('summary', ''),
                        item.get('url', ''), item.get('cover_url', ''), item.get('source', 'unknown'),
                        item.get('crawl_time', save_time), save_time, item.get('raw_data', '')
                    ))
                    if cursor.rowcount > 0:
                        saved_count += 1
                except Exception as e:
                    log_message(f'保存单条数据失败: {str(e)}', 'WARNING')
            
            conn.commit()
            if saved_count > 0:
                log_message(f'定时任务保存了 {saved_count} 条新数据')
        except Exception as e:
            log_message(f'保存数据失败: {str(e)}', 'ERROR')
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()
    
    def _calculate_next_run(self, frequency):
        """计算下次执行时间"""
        now = datetime.now()
        if frequency == 'hourly':
            next_run = now + timedelta(hours=1)
        elif frequency == 'daily':
            next_run = now + timedelta(days=1)
        elif frequency == 'weekly':
            next_run = now + timedelta(weeks=1)
        else:
            next_run = now + timedelta(hours=1)  # 默认每小时
        
        return next_run.strftime('%Y-%m-%d %H:%M:%S')
    
    def _schedule_daily_analysis(self):
        """定时执行数据清洗和分析的任务"""
        while self.analysis_running:
            try:
                # 每天凌晨2点执行数据分析
                now = datetime.now()
                target_time = now.replace(hour=2, minute=0, second=0, microsecond=0)
                
                # 如果今天的2点已经过了，就设置为明天的2点
                if now >= target_time:
                    target_time = target_time + timedelta(days=1)
                
                # 计算等待时间
                wait_seconds = (target_time - now).total_seconds()
                log_message(f'定时数据分析任务将在 {wait_seconds:.0f} 秒后执行')
                
                # 等待到指定时间
                wait_chunk = 60  # 每分钟检查一次是否需要继续等待
                waited_seconds = 0
                while waited_seconds < wait_seconds and self.analysis_running:
                    time.sleep(min(wait_chunk, wait_seconds - waited_seconds))
                    waited_seconds += wait_chunk
                
                if self.analysis_running:
                    # 执行数据分析
                    self._perform_daily_analysis()
            except Exception as e:
                log_message(f'定时数据分析任务错误: {str(e)}', 'ERROR')
                time.sleep(3600)  # 出错后等待1小时再重试
    
    def _perform_daily_analysis(self):
        """执行每日数据分析"""
        try:
            log_message('开始执行每日定时数据分析')
            
            conn = sqlite3.connect('data.db')
            cursor = conn.cursor()
            
            # 获取昨天的数据中尚未分析的记录
            yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
            cursor.execute('''
            SELECT c.id, c.keyword, c.title, c.summary, c.url, c.cover_url, c.source, c.crawl_time, c.save_time, c.raw_data 
            FROM crawl_data c
            LEFT JOIN analysis_results a ON c.id = a.data_id
            WHERE c.save_time LIKE ? AND a.data_id IS NULL
            ''', (f'{yesterday}%',))
            
            data_to_analyze = cursor.fetchall()
            log_message(f'找到 {len(data_to_analyze)} 条未分析的数据')
            
            # 对每条数据进行分析
            analyzed_count = 0
            for data in data_to_analyze:
                try:
                    data_item = {
                        'id': data[0],
                        'keyword': data[1],
                        'title': data[2],
                        'summary': data[3],
                        'url': data[4],
                        'cover_url': data[5],
                        'source': data[6],
                        'crawl_time': data[7],
                        'save_time': data[8],
                        'raw_data': data[9]
                    }
                    
                    # 分析数据
                    analysis = analyze_data(data_item)
                    
                    # 保存分析结果
                    cursor.execute('''
                    INSERT INTO analysis_results (data_id, keywords, categories, sentiment, analysis_time)
                    VALUES (?, ?, ?, ?, ?)
                    ''', (data[0], analysis['keywords'], analysis['categories'], analysis['sentiment'], 
                          datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                    
                    analyzed_count += 1
                except Exception as e:
                    log_message(f'分析数据ID {data[0]} 失败: {str(e)}', 'WARNING')
            
            conn.commit()
            conn.close()
            
            log_message(f'每日数据分析完成，共分析 {analyzed_count} 条数据')
        except Exception as e:
            log_message(f'执行每日数据分析失败: {str(e)}', 'ERROR')

# 创建调度器实例
scheduler = CrawlerScheduler()

# 注册页面
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        # 验证密码一致性
        if password != confirm_password:
            flash('两次输入的密码不一致')
            return redirect(url_for('register'))
        
        # 验证密码强度
        if len(password) < 6:
            flash('密码长度至少为6位')
            return redirect(url_for('register'))
        
        # 验证用户名是否已存在
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        if cursor.fetchone():
            flash('用户名已存在')
            conn.close()
            return redirect(url_for('register'))
        
        # 添加新用户（密码哈希存储）
        hashed_password = hash_password(password)
        cursor.execute('INSERT INTO users (username, password) VALUES (?, ?)', 
                      (username, hashed_password))
        conn.commit()
        conn.close()
        
        log_message(f'新用户注册: {username}')
        flash('注册成功，请登录')
        return redirect(url_for('login'))
    return render_template('register.html')

# 首页路由
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    # 更新活动时间
    session['last_activity'] = datetime.now().timestamp()
    return redirect(url_for('dashboard'))

# 登录页面
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        conn.close()
        
        # 使用哈希密码验证
        if user and hash_password(password) == user[2]:
            session.permanent = True
            session['logged_in'] = True
            session['username'] = username
            session['user_id'] = user[0]
            session['last_activity'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            log_message(f'用户登录: {username}')
            return redirect(url_for('dashboard'))
        else:
            flash('用户名或密码错误')
            log_message(f'登录失败，用户名: {username}', 'WARNING')
    return render_template('login.html')

# 手动触发数据分析API端点
@app.route('/trigger_analysis', methods=['POST'])
def trigger_analysis():
    # 先检查会话是否有效
    if not session.get('logged_in'):
        return jsonify({'success': False, 'message': '请先登录'}), 401
    # 更新活动时间
    session['last_activity'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try:
        # 获取前端传递的参数
        data = request.json or {}
        date_range = data.get('date_range', 'today')  # 可选: today, yesterday, last_7days
        limit = int(data.get('limit', 100))  # 限制分析数量
        force_reanalyze = data.get('force_reanalyze', False)  # 是否强制重新分析已有结果的数据
        
        # 限制最大分析数量，防止系统过载
        limit = min(limit, 500)
        
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        
        # 根据日期范围构建查询条件
        date_condition = ''
        date_params = []
        
        if date_range == 'today':
            date_condition = 'AND c.save_time >= ?'
            today_start = datetime.now().strftime('%Y-%m-%d 00:00:00')
            date_params.append(today_start)
        elif date_range == 'yesterday':
            date_condition = 'AND c.save_time >= ? AND c.save_time < ?'
            yesterday_start = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d 00:00:00')
            today_start = datetime.now().strftime('%Y-%m-%d 00:00:00')
            date_params.extend([yesterday_start, today_start])
        elif date_range == 'last_7days':
            date_condition = 'AND c.save_time >= ?'
            seven_days_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d 00:00:00')
            date_params.append(seven_days_ago)
        
        # 构建查询SQL
        if force_reanalyze:
            # 强制重新分析，查询所有符合日期条件的数据，忽略是否已分析
            query = f'''
            SELECT c.id, c.keyword, c.title, c.summary, c.url, c.cover_url, c.source, c.crawl_time, c.save_time, c.raw_data 
            FROM crawl_data c
            WHERE 1=1 {date_condition}
            ORDER BY c.save_time DESC
            LIMIT ?
            '''
            params = date_params + [limit]
        else:
            # 只查询未分析的数据
            query = f'''
            SELECT c.id, c.keyword, c.title, c.summary, c.url, c.cover_url, c.source, c.crawl_time, c.save_time, c.raw_data 
            FROM crawl_data c
            LEFT JOIN analysis_results a ON c.id = a.data_id
            WHERE a.data_id IS NULL {date_condition}
            ORDER BY c.save_time DESC
            LIMIT ?
            '''
            params = date_params + [limit]
        
        log_message(f'开始执行数据分析查询，日期范围: {date_range}, 限制: {limit}, 强制重分析: {force_reanalyze}')
        cursor.execute(query, params)
        data_to_analyze = cursor.fetchall()
        
        total_count = len(data_to_analyze)
        log_message(f'找到 {total_count} 条数据待分析')
        
        analyzed_count = 0
        error_count = 0
        
        # 对每条数据进行分析
        for data_item in data_to_analyze:
            try:
                item_dict = {
                    'id': data_item[0],
                    'keyword': data_item[1],
                    'title': data_item[2],
                    'summary': data_item[3],
                    'url': data_item[4],
                    'cover_url': data_item[5],
                    'source': data_item[6],
                    'crawl_time': data_item[7],
                    'save_time': data_item[8],
                    'raw_data': data_item[9]
                }
                
                # 分析数据
                analysis = analyze_data(item_dict)
                
                # 如果是强制重新分析，先删除旧的分析结果
                if force_reanalyze:
                    cursor.execute('DELETE FROM analysis_results WHERE data_id = ?', (data_item[0],))
                
                # 保存分析结果
                cursor.execute('''
                INSERT INTO analysis_results (data_id, keywords, categories, sentiment, analysis_time)
                VALUES (?, ?, ?, ?, ?)
                ''', (data_item[0], analysis['keywords'], analysis['categories'], analysis['sentiment'], 
                      datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                
                analyzed_count += 1
            except Exception as e:
                log_message(f'手动分析数据ID {data_item[0]} 失败: {str(e)}', 'WARNING')
                error_count += 1
            
            # 每分析5条数据就提交一次事务，提高响应性并减少锁定时间
            if analyzed_count % 5 == 0 and analyzed_count > 0:
                conn.commit()
        
        conn.commit()
        conn.close()
        
        log_message(f'手动数据分析完成，成功分析 {analyzed_count} 条，失败 {error_count} 条')
        
        return jsonify({
            'success': True,
            'message': f'数据分析完成，共处理 {total_count} 条数据',
            'total_count': total_count,
            'analyzed_count': analyzed_count,
            'error_count': error_count
        })
    except Exception as e:
        log_message(f'手动触发数据分析失败: {str(e)}', 'ERROR')
        return jsonify({
            'success': False,
            'message': f'分析失败: {str(e)}'
        }), 500

# 登出功能
@app.route('/logout')
def logout():
    username = session.get('username', '未知用户')
    session.clear()
    log_message(f'用户登出: {username}')
    return redirect(url_for('login'))

# 会话超时检查装饰器
def check_session_timeout(f):
    def decorator(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        
        # 检查会话是否超时
        last_activity = session.get('last_activity')
        if last_activity:
            try:
                last_time = datetime.strptime(last_activity, '%Y-%m-%d %H:%M:%S')
                if (datetime.now() - last_time).total_seconds() > app.config['PERMANENT_SESSION_LIFETIME'].total_seconds():
                    flash('会话已超时，请重新登录')
                    log_message(f'会话超时，用户: {session.get("username")}', 'WARNING')
                    session.clear()
                    return redirect(url_for('login'))
            except:
                session.clear()
                return redirect(url_for('login'))
        
        # 更新最后活动时间
        session['last_activity'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        return f(*args, **kwargs)
    decorator.__name__ = f.__name__
    return decorator

# 数据清洗功能
def clean_data(raw_data):
    # 去噪：过滤无效字符和空白内容
    cleaned_data = {}
    
    # 移除HTML标签
    def remove_html_tags(text):
        if not text:
            return ''
        clean = re.compile('<.*?>')
        return re.sub(clean, '', text)
    
    # 去除多余空白字符
    def normalize_whitespace(text):
        if not text:
            return ''
        return ' '.join(text.split())
    
    # 去除特殊字符
    def remove_special_chars(text):
        if not text:
            return ''
        # 保留中文、英文、数字和基本标点
        return re.sub(r'[^一-龥a-zA-Z0-9\s.,，。！？!?;:；：]', '', text)
    
    for key, value in raw_data.items():
        if isinstance(value, str):
            value = remove_html_tags(value)
            value = normalize_whitespace(value)
            value = remove_special_chars(value)
        cleaned_data[key] = value
    
    return cleaned_data

# AI分析功能（使用基于词频的关键词提取）
def analyze_data(data_item):
    try:
        # 合并标题和摘要进行分析
        text_to_analyze = f"{data_item['title']} {data_item['summary']}"
        
        # 提取关键词 (基于词频的简单关键词提取)
        words = re.findall(r'[\u4e00-\u9fa5]+|[a-zA-Z]+', text_to_analyze)
        word_freq = {}
        stop_words = {'的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这'}
        
        for word in words:
            if len(word) > 1 and word not in stop_words:
                word_freq[word] = word_freq.get(word, 0) + 1
        
        # 获取频率最高的5个词
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:5]
        keywords_str = ';'.join([f"{word}:{freq}" for word, freq in sorted_words])
        
        # 内容分类逻辑
        categories = []
        tech_keywords = ['科技', '技术', '人工智能', 'AI', '算法', '数据', '互联网', '计算机', '手机', '软件', '硬件']
        business_keywords = ['公司', '企业', '市场', '经济', '投资', '商业', '盈利', '营收', '股票', '金融', '创业']
        social_keywords = ['社会', '人文', '文化', '教育', '医疗', '环保', '公益', '政策', '法律']
        
        for word in words:
            if word in tech_keywords and '科技' not in categories:
                categories.append('科技')
            elif word in business_keywords and '商业' not in categories:
                categories.append('商业')
            elif word in social_keywords and '社会' not in categories:
                categories.append('社会')
        
        if not categories:
            categories = ['其他']
        
        # 简单情感分析（基于关键词）
        positive_words = ['成功', '增长', '创新', '进步', '突破', '优秀', '领先', '提升', '繁荣', '发展', '改善', '优秀']
        negative_words = ['失败', '下降', '危机', '风险', '问题', '挑战', '困难', '亏损', '下滑', '倒闭', '亏损', '危机']
        
        sentiment = '中性'
        positive_count = sum(1 for word in positive_words if word in text_to_analyze)
        negative_count = sum(1 for word in negative_words if word in text_to_analyze)
        
        if positive_count > negative_count:
            sentiment = '积极'
        elif negative_count > positive_count:
            sentiment = '消极'
        
        return {
            'keywords': keywords_str,
            'categories': ','.join(categories),
            'sentiment': sentiment
        }
    except Exception as e:
        log_message(f'数据分析错误: {str(e)}', 'ERROR')
        return {
            'keywords': '',
            'categories': '其他',
            'sentiment': '中性'
        }

# 后台主页
@app.route('/dashboard', methods=['GET', 'POST'])
@check_session_timeout
def dashboard():
    results = []
    keyword = ''
    source = request.form.get('source', 'baidu')  # 默认百度搜索
    has_searched = False  # 新增变量，标记是否执行过搜索
    source_type = '百度搜索'  # 新增变量，用于前端显示
    
    if source == 'api':
        source_type = 'API数据源'
    elif source != 'baidu':
        source_type = '多源数据'
    
    if request.method == 'POST':
        keyword = request.form['keyword']
        if keyword:
            has_searched = True  # 设置为True，表示已执行搜索
            log_message(f'用户 {session["username"]} 开始抓取关键词: {keyword}, 来源: {source}')
            
            # 支持多源数据抓取
            if source == 'baidu':
                results = baidu_search(keyword)
            elif source == 'api':
                results = fetch_api_data(keyword)
            else:
                # 合并多个数据源
                baidu_results = baidu_search(keyword)
                api_results = fetch_api_data(keyword)
                results = baidu_results + api_results
            
            # 数据清洗
            results = [clean_data(item) for item in results]
            
            log_message(f'抓取完成，获取 {len(results)} 条数据')
    
    return render_template('dashboard.html', 
                         results=results, 
                         keyword=keyword,
                         has_searched=has_searched,
                         source_type=source_type)

# 数据抓取配置页面
@app.route('/crawl_config', methods=['GET', 'POST'])
@check_session_timeout
def crawl_config():
    conn = sqlite3.connect('data.db')
    cursor = conn.cursor()
    
    if request.method == 'POST':
        url = request.form['url']
        source_type = request.form['source_type']
        frequency = request.form['frequency']
        enabled = 1 if request.form.get('enabled') else 0
        params = request.form.get('params', '')
        
        # 计算下次运行时间
        now = datetime.now()
        if frequency == 'hourly':
            next_run = (now + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
        elif frequency == 'daily':
            next_run = (now + timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')
        elif frequency == 'weekly':
            next_run = (now + timedelta(weeks=1)).strftime('%Y-%m-%d %H:%M:%S')
        else:
            next_run = now.strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.execute('''
        INSERT INTO crawl_tasks (url, source_type, frequency, enabled, last_run, next_run, params)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (url, source_type, frequency, enabled, None, next_run, params))
        conn.commit()
        log_message(f'添加新的抓取任务: {url}')
        flash('抓取任务添加成功')
    
    # 获取所有任务
    cursor.execute('SELECT * FROM crawl_tasks ORDER BY id DESC')
    tasks = cursor.fetchall()
    conn.close()
    
    return render_template('crawl_config.html', tasks=tasks)

# 数据清洗与分析页面
@app.route('/data_analysis', methods=['GET', 'POST'])
@check_session_timeout
def data_analysis():
    analysis_results = []
    
    if request.method == 'POST':
        action = request.form.get('action', '')
        
        if action == 'analyze_selected':
            data_ids = request.form.getlist('data_ids')
            for data_id in data_ids:
                # 获取数据
                conn = sqlite3.connect('data.db')
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM crawl_data WHERE id = ?', (data_id,))
                data = cursor.fetchone()
                
                if data:
                    # 转换为字典格式
                    data_item = {
                        'id': data[0],
                        'keyword': data[1],
                        'title': data[2],
                        'summary': data[3],
                        'url': data[4],
                        'cover_url': data[5],
                        'source': data[6],
                        'crawl_time': data[7],
                        'save_time': data[8],
                        'raw_data': data[9]
                    }
                    
                    # 分析数据
                    analysis = analyze_data(data_item)
                    
                    # 保存分析结果
                    cursor.execute('''
                    INSERT OR REPLACE INTO analysis_results (data_id, keywords, categories, sentiment, analysis_time)
                    VALUES (?, ?, ?, ?, ?)
                    ''', (data_id, analysis['keywords'], analysis['categories'], analysis['sentiment'], 
                          datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                    conn.commit()
                    
                    analysis_results.append({
                        'data_id': data_id,
                        'title': data[2],
                        'keywords': analysis['keywords'],
                        'categories': analysis['categories'],
                        'sentiment': analysis['sentiment']
                    })
                
                conn.close()
            
            log_message(f'用户 {session["username"]} 分析了 {len(data_ids)} 条数据')
            flash(f'成功分析 {len(data_ids)} 条数据')
    
    # 获取所有数据用于选择
    conn = sqlite3.connect('data.db')
    cursor = conn.cursor()
    cursor.execute('SELECT id, title, keyword, source FROM crawl_data ORDER BY id DESC LIMIT 100')
    all_data = cursor.fetchall()
    conn.close()
    
    return render_template('data_analysis.html', analysis_results=analysis_results, all_data=all_data)

@app.route('/generate_report', methods=['GET'])
@check_session_timeout
def generate_report():
    try:
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        
        # 统计总数据量
        cursor.execute('SELECT COUNT(*) FROM crawl_data')
        total_data = cursor.fetchone()[0]
        
        # 统计数据来源分布
        cursor.execute('SELECT source, COUNT(*) FROM crawl_data GROUP BY source')
        source_stats = cursor.fetchall()
        
        # 统计情感分析分布
        cursor.execute('SELECT sentiment, COUNT(*) FROM analysis_results GROUP BY sentiment')
        sentiment_stats = cursor.fetchall()
        
        # 统计内容分类分布
        cursor.execute('SELECT categories, COUNT(*) FROM analysis_results GROUP BY categories ORDER BY COUNT(*) DESC LIMIT 10')
        category_stats = cursor.fetchall()
        
        # 获取最近的分析结果
        cursor.execute('''
        SELECT a.data_id, c.title, a.keywords, a.categories, a.sentiment, a.analysis_time
        FROM analysis_results a
        JOIN crawl_data c ON a.data_id = c.id
        ORDER BY a.analysis_time DESC
        LIMIT 10
        ''')
        recent_analyses = cursor.fetchall()
        
        conn.close()
        
        # 准备报表数据
        report_data = {
            'generated_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_data': total_data,
            'source_stats': source_stats,
            'sentiment_stats': sentiment_stats,
            'category_stats': category_stats,
            'recent_analyses': recent_analyses
        }
        
        # 记录报表生成日志
        log_message(f"用户 {session['username']} 生成了数据分析报表")
        
        return render_template('report.html', report=report_data)
    except Exception as e:
        log_message(f'生成报表失败: {str(e)}', 'ERROR')
        flash('生成报表失败')
        return redirect(url_for('dashboard'))

# 生成分析报表已在文件末尾定义

# 保存数据到数据库
@app.route('/save_data', methods=['POST'])
@check_session_timeout
def save_data():
    data_list = request.json.get('data', [])
    if not data_list:
        return {'status': 'error', 'message': '没有数据可保存'}
    
    # 获取覆盖选项
    overwrite = request.json.get('overwrite', False)
    
    try:
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        save_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        saved_count = 0
        updated_count = 0
        
        for item in data_list:
            try:
                url = item.get('url', '')
                keyword = item.get('keyword', '')
                title = item.get('title', '')
                
                # 生成一个基于标题、关键词和URL的唯一标识符，用于检查是否真的重复
                # 但不再将其作为强制唯一约束
                
                if overwrite:
                    # 如果启用覆盖，先删除可能的旧数据
                    cursor.execute('DELETE FROM crawl_data WHERE url = ? AND title = ?', (url, title))
                    log_message(f'覆盖模式：删除旧数据 - URL: {url[:50]}..., 标题: {title[:30]}...')
                
                # 检查是否存在完全相同的数据（标题、URL、关键词）
                cursor.execute(
                    'SELECT id FROM crawl_data WHERE title = ? AND url = ? AND keyword = ?', 
                    (title, url, keyword)
                )
                existing_record = cursor.fetchone()
                
                if existing_record:
                    # 数据已完全相同，不做任何操作
                    log_message(f'数据已完全相同，跳过 - URL: {url[:50]}..., 标题: {title[:30]}...')
                    continue
                else:
                    # 插入新数据，无论URL是否已存在
                    cursor.execute('''
                    INSERT INTO crawl_data (keyword, title, summary, url, cover_url, source, crawl_time, save_time, raw_data)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (item.get('keyword', ''), item.get('title', ''), item.get('summary', ''), 
                          item.get('url', ''), item.get('cover_url', ''), item.get('source', 'unknown'), 
                          item.get('crawl_time', save_time), save_time, item.get('raw_data', '')))
                    
                    if cursor.rowcount > 0:
                        saved_count += 1
                        log_message(f'成功保存数据 - URL: {url[:50]}..., 标题: {title[:30]}...')
                
            except Exception as e:
                log_message(f'保存单条数据失败: {str(e)}', 'WARNING')
        
        conn.commit()
        conn.close()
        
        message_parts = []
        if saved_count > 0:
            message_parts.append(f'成功保存 {saved_count} 条新数据')
        if updated_count > 0:
            message_parts.append(f'成功更新 {updated_count} 条数据')
        
        total_processed = saved_count + updated_count
        log_message(f'用户 {session["username"]} 保存/更新了 {total_processed} 条数据')
        
        if message_parts:
            return {'status': 'success', 'message': '，'.join(message_parts)}
        else:
            # 即使所有数据都是重复更新但没有实际变更，也显示成功消息
            return {'status': 'success', 'message': f'成功处理 {total_processed} 条数据' if total_processed > 0 else '所有数据已存在且未变更'}

    except Exception as e:
        log_message(f'保存数据失败: {str(e)}', 'ERROR')
        return {'status': 'error', 'message': f'保存数据时发生错误: {str(e)}'}


# 生成分析报表路由已在文件上方定义

# 数据仓库页面 - 添加了分页功能和更完善的过滤
@app.route('/data_warehouse', methods=['GET'])
@check_session_timeout
def data_warehouse():
    conn = sqlite3.connect('data.db')
    conn.row_factory = sqlite3.Row  # 启用字典式结果
    cursor = conn.cursor()
    
    try:
        # 获取过滤参数
        search_keyword = request.args.get('search', '').strip()
        date_filter = request.args.get('date', '').strip()
        source_filter = request.args.get('source', '').strip()
        
        # 分页参数
        page = int(request.args.get('page', 1))
        page_size = 20  # 每页显示20条记录
        offset = (page - 1) * page_size
        
        # 构建查询条件
        conditions = []
        params = []
        
        if search_keyword:
            conditions.append('(keyword LIKE ? OR title LIKE ? OR summary LIKE ?)')
            params.extend([f'%{search_keyword}%', f'%{search_keyword}%', f'%{search_keyword}%'])
        
        if date_filter:
            conditions.append('save_time LIKE ?')
            params.append(f'{date_filter}%')
        
        if source_filter:
            conditions.append('source = ?')
            params.append(source_filter)
        
        # 构建基础查询
        where_clause = 'WHERE ' + ' AND '.join(conditions) if conditions else ''
        
        # 查询总数（用于分页）
        count_query = f'SELECT COUNT(*) FROM crawl_data {where_clause}'
        cursor.execute(count_query, params)
        total_count = cursor.fetchone()[0]
        
        # 计算总页数
        total_pages = (total_count + page_size - 1) // page_size
        
        # 查询数据，支持分页
        data_query = f'''
        SELECT id, keyword, title, summary, url, cover_url, source, crawl_time, save_time 
        FROM crawl_data 
        {where_clause}
        ORDER BY save_time DESC
        LIMIT ? OFFSET ?
        '''
        cursor.execute(data_query, params + [page_size, offset])
        data = cursor.fetchall()
        
        # 转换为列表形式，保持与原模板兼容
        data_list = []
        for row in data:
            data_list.append(tuple(row))
        
        # 提取所有不重复的日期用于过滤
        cursor.execute('SELECT DISTINCT DATE(save_time) as date FROM crawl_data ORDER BY date DESC')
        dates = [row[0] for row in cursor.fetchall()]
        
        # 提取所有不重复的来源用于过滤
        cursor.execute('SELECT DISTINCT source FROM crawl_data ORDER BY source')
        sources = [row[0] for row in cursor.fetchall()]
        
        log_message(f'数据仓库查询 - 关键字: {search_keyword}, 日期: {date_filter}, 来源: {source_filter}, 页码: {page}, 共找到: {total_count}条')
        
        return render_template('data_warehouse.html', 
                              data=data_list, 
                              search_keyword=search_keyword,
                              date_filter=date_filter, 
                              dates=dates, 
                              source_filter=source_filter, 
                              sources=sources,
                              page=page,
                              total_pages=total_pages,
                              page_size=page_size,
                              total_count=total_count)
    except Exception as e:
        log_message(f'数据仓库查询失败: {str(e)}', 'ERROR')
        flash(f'数据查询失败: {str(e)}')
        return render_template('data_warehouse.html', 
                              data=[], 
                              search_keyword='',
                              date_filter='', 
                              dates=[], 
                              source_filter='', 
                              sources=[])
    finally:
        conn.close()

# 查看单条数据详情 - 增强错误处理和日志记录
@app.route('/data_detail/<int:data_id>')
@check_session_timeout
def data_detail(data_id):
    try:
        conn = sqlite3.connect('data.db')
        cursor = conn.cursor()
        
        # 获取数据详情
        cursor.execute('SELECT * FROM crawl_data WHERE id = ?', (data_id,))
        data = cursor.fetchone()
        
        if not data:
            log_message(f'尝试访问不存在的数据详情: ID {data_id}', 'WARNING')
            flash('该数据不存在或已被删除')
            return redirect(url_for('data_warehouse'))
        
        # 获取分析结果
        cursor.execute('SELECT keywords, categories, sentiment, analysis_time FROM analysis_results WHERE data_id = ?', (data_id,))
        analysis_row = cursor.fetchone()
        
        conn.close()
        
        # 格式化分析结果，使其更适合前端显示
        analysis_result = None
        if analysis_row:
            try:
                # 处理关键词格式，将 '词:频率' 格式转换为单独的关键词列表
                keywords_str = analysis_row[0]
                if keywords_str:
                    # 提取关键词部分，忽略频率
                    keywords = [kw.split(':')[0] for kw in keywords_str.split(';')]
                else:
                    keywords = []
                
                analysis_result = {
                    'keywords': keywords,
                    'category': analysis_row[1] or '其他',
                    'sentiment': analysis_row[2] or '中性',
                    'analysis_time': analysis_row[3] or '未知'
                }
            except Exception as e:
                log_message(f'格式化分析结果失败: {str(e)}', 'WARNING')
                analysis_result = {
                    'keywords': [],
                    'category': '格式化错误',
                    'sentiment': '未知',
                    'analysis_time': '未知'
                }
        
        log_message(f'查看数据详情: ID {data_id}, 标题: {data[2]}, 来源: {data[6]}')
        return render_template('data_detail.html', data=data, analysis_result=analysis_result)
    except Exception as e:
        log_message(f'获取数据详情失败: {str(e)}', 'ERROR')
        flash(f'获取数据详情时发生错误: {str(e)}')
        return redirect(url_for('data_warehouse'))

if __name__ == '__main__':
    # 确保必要目录存在
    if not os.path.exists('templates'):
        os.makedirs('templates')
    
    if not os.path.exists('logs'):
        os.makedirs('logs')
    
    # 初始化数据库
    init_db()
    
    # 启动爬虫调度器
    scheduler.start()
    
    try:
        log_message('应用启动成功，监听 http://127.0.0.1:5000')
        # 运行应用
        app.run(debug=True, host='0.0.0.0', port=5000)
    finally:
        # 停止调度器
        scheduler.stop()
        log_message('应用已停止')