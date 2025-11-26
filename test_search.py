"""
Description: 测试行业资讯联网搜索API接口
Notes: 使用aiohttp进行异步HTTP请求，处理SSE流式响应
路径说明: 接口路径为 /stream/search-industry-news/（流式接口统一前缀 /stream/）
"""

import asyncio
import json
import os
import aiohttp
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

# ===== 测试配置 =====
# 本地测试：直连后端服务（后端监听根路径）
# 生产测试：通过nginx代理（需要加 /stream/search-industry-news/ 前缀）
TEST_ENV = "local"  # "local" 或 "production"

if TEST_ENV == "local":
    BASE_URL = "http://localhost:8848/"
elif TEST_ENV == "production":
    BASE_URL = "https://test.interview.aistar.com/stream/search-industry-news/"
else:
    raise ValueError("TEST_ENV 必须是 'local' 或 'production'")

async def test_search_industry_news():
    """
    测试行业资讯搜索接口。
    
    发送POST请求到接口，处理SSE流式响应并实时打印结果。
    """
    url = BASE_URL
    
    # 测试参数
    payload = {
        "industry": "教育培训",
        "position": "理科教师",
        "user_id": "test_user_001",  # 必需参数：用户唯一标识符
        "role": "学生"
    }
    
    logger.info(f"开始测试 - URL: {url}")
    logger.info(f"测试参数: {json.dumps(payload, ensure_ascii=False)}")
    print("\n" + "="*70)
    print(f"📍 测试URL: {url}")
    print(f"🌐 测试环境: {TEST_ENV.upper()}")
    print(f"📋 测试参数: {json.dumps(payload, ensure_ascii=False, indent=2)}")
    print("="*70 + "\n")
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"}
            ) as response:
                
                if response.status != 200:
                    logger.error(f"请求失败，状态码: {response.status}")
                    print(f"❌ 请求失败: {response.status}")
                    return
                
                logger.info("开始接收流式响应...")
                print("📡 接收流式响应中...\n")
                
                request_id = None  # 用于存储请求ID
                
                # 处理SSE流式响应（按行读取）
                buffer = b""
                async for chunk in response.content.iter_any():
                    buffer += chunk
                    
                    # 按行分割处理
                    while b"\n" in buffer:
                        line_bytes, buffer = buffer.split(b"\n", 1)
                        line = line_bytes.decode('utf-8').strip()
                        
                        # SSE格式以 "data: " 开头
                        if not line:
                            continue
                            
                        if line.startswith("data: "):
                            data_str = line[6:]  # 去掉 "data: " 前缀
                            
                            try:
                                data = json.loads(data_str)
                                code = data.get("code")
                                message = data.get("message")
                                content = data.get("data", {}).get("content")
                                current_request_id = data.get("request_id")
                                
                                # 首次获取request_id时记录
                                if current_request_id and not request_id:
                                    request_id = current_request_id
                                    print(f"🆔 请求ID: {request_id}\n")
                                    logger.info(f"Request ID: {request_id}")
                                
                                if message == "行业快报开始查询":
                                    # 查询开始
                                    print("🚀 开始查询行业快报...")
                                    logger.info(f"[{request_id}] 收到开始标记")
                                
                                elif message == "搜索源":
                                    # 搜索来源信息
                                    if content:
                                        total = content.get("total", 0)
                                        sources = content.get("sources", [])
                                        
                                        print(f"\n🔍 搜索来源（共{total}个）:")
                                        print("-" * 60)
                                        for source in sources:
                                            index = source.get("index", "")
                                            title = source.get("title", "")
                                            url = source.get("url", "")
                                            print(f"  [{index}] {title}")
                                            print(f"      {url}")
                                        print("-" * 60 + "\n")
                                        
                                        logger.info(f"[{request_id}] 收到搜索来源: {total}个")
                                
                                elif message == "正文内容":
                                    # 内容流
                                    if content:
                                        print(content, end="", flush=True)
                                    
                                elif message == "行业快报查询结束":
                                    # 完成标记
                                    print("\n\n" + "="*60)
                                    print("✅ 搜索完成")
                                    print("="*60)
                                    logger.info(f"[{request_id}] 响应接收完成")
                                
                                elif code == 429:
                                    # 限流错误（请求过于频繁或并发已满）
                                    remaining_seconds = content.get("remaining_seconds") if content else None
                                    if remaining_seconds:
                                        print(f"\n⚠️ {message}（剩余 {remaining_seconds} 秒）")
                                    else:
                                        print(f"\n⚠️ {message}")
                                    logger.warning(f"[{request_id}] 触发限流: {message}")
                                
                                elif code == 500:
                                    # 服务器错误
                                    print(f"\n❌ 错误: {message}")
                                    logger.error(f"[{request_id}] 收到错误: {message}")
                            
                            except json.JSONDecodeError as e:
                                logger.warning(f"JSON解析失败: {e}, 原始数据: {data_str}")
    
    except aiohttp.ClientError as e:
        logger.error(f"网络请求异常: {str(e)}")
        print(f"\n❌ 网络请求异常: {str(e)}")
    
    except Exception as e:
        logger.error(f"测试过程发生异常: {str(e)}")
        print(f"\n❌ 测试异常: {str(e)}")

async def main():
    """
    主函数：运行所有测试。
    """
    print("\n🚀 开始测试行业资讯搜索API")
    print(f"🌐 测试环境: {TEST_ENV.upper()}")
    print(f"📍 接口地址: {BASE_URL}\n")
    
    await test_search_industry_news()

if __name__ == "__main__":
    # 运行异步主函数
    asyncio.run(main())

