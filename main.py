"""
Description: 基于大模型的联网搜索功能的FastAPI接口，获取岗位相关的最新信息，呈现给用户。
Notes: 使用dashscope可获得较全功能，使用openai方式只能获得部分功能。
Reference: https://help.aliyun.com/zh/model-studio/web-search
"""

import os
import json
import asyncio
import uuid
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Dict
from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from dashscope.aigc.generation import AioGeneration
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理。
    
    启动时：启动后台清理任务
    关闭时：清理资源
    """
    # 启动时执行
    logger.info("启动后台清理任务：定期清理过期时间戳")
    cleanup_task = asyncio.create_task(cleanup_expired_timestamps())
    
    yield  # 应用运行期间
    
    # 关闭时执行
    logger.info("应用关闭，取消后台清理任务")
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        logger.info("后台清理任务已取消")

app = FastAPI(
    title="行业资讯联网搜索API",
    description="基于大模型的联网搜索功能，获取岗位相关的最新信息",
    version="1.0.0",
    lifespan=lifespan
)

# 添加CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境中应该设置具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 从环境变量中获取DASHSCOPE_API_KEY，避免每次接口调用时都从环境变量中获取。
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY")
# 全局限流和防抖控制
RPS_LIMIT = 14  # RPS限流：每秒请求数上限（阿里限制15RPS，留1个余量）
DEBOUNCE_INTERVAL = 30  # 防抖时间间隔（秒），同一用户查询相同岗位30秒内不允许重复请求
TIMESTAMP_CLEANUP_INTERVAL = 300  # 时间戳清理间隔（秒），5分钟清理一次过期记录（优化内存使用）
request_timestamps: list[float] = []  # 滑动窗口：记录最近1秒内的请求时间戳
rps_lock = asyncio.Lock()  # 保护RPS滑动窗口的异步锁
user_last_request_time: Dict[tuple[str, str, str], float] = {}  # 记录用户上次请求的时间 {(user_id, industry, position): timestamp}
user_time_lock = asyncio.Lock()  # 保护用户时间戳字典的异步锁

async def cleanup_expired_timestamps():
    """
    后台任务：定期清理过期的用户时间戳记录，防止内存泄漏。
    
    每隔 TIMESTAMP_CLEANUP_INTERVAL 秒执行一次，删除超过 DEBOUNCE_INTERVAL 的记录。
    """
    while True:
        try:
            await asyncio.sleep(TIMESTAMP_CLEANUP_INTERVAL)
            async with user_time_lock:
                current_time = time.time()
                expired_keys = [
                    debounce_key for debounce_key, timestamp in user_last_request_time.items()
                    if current_time - timestamp > DEBOUNCE_INTERVAL
                ]
                for debounce_key in expired_keys:
                    del user_last_request_time[debounce_key]
                
                if expired_keys:
                    logger.info(f"清理过期时间戳记录: 删除 {len(expired_keys)} 条记录，剩余 {len(user_last_request_time)} 条")
        except Exception as e:
            logger.error(f"清理时间戳时发生错误: {str(e)}")

async def generate_industry_news(
    industry: str,
    position: str,
    user_id: str,
    role: str = "学生",
    model: str = "qwen-plus",
    request_id: str = None
) -> AsyncGenerator[str, None]:
    """
    异步生成器：流式返回行业资讯。
    
    Args:
        industry: 行业领域（第1级）
        position: 具体岗位（第3级）
        user_id: 用户唯一标识符
        role: 目标用户角色（"学生" 或 "职场人"）
        model: 使用的模型名称
        request_id: 请求唯一标识符
        
    Yields:
        str: JSON格式的数据块，包含搜索来源或内容
    """
    
    # 资源预留标记，用于失败时回滚
    user_timestamp_reserved = False  # 用户时间戳是否已预留
    rps_timestamp_added = False  # RPS时间戳是否已添加
    rps_timestamp_value = None  # RPS时间戳的具体值
    
    # 1. 防抖检查：同一用户查询相同岗位30秒内不允许重复请求
    # 采用"预留+确认"机制：立即占用时间戳，防止并发请求通过检查
    # 防抖键：(user_id, industry, position) 组合，允许用户切换岗位
    debounce_key = (user_id, industry, position)
    
    async with user_time_lock:
        current_time = time.time()
        last_request_time = user_last_request_time.get(debounce_key, 0)
        time_since_last_request = current_time - last_request_time
        
        if time_since_last_request < DEBOUNCE_INTERVAL:
            remaining_time = int(DEBOUNCE_INTERVAL - time_since_last_request)
            logger.warning(f"[{request_id}] 用户 {user_id} 查询 [{industry}-{position}] 过于频繁，距上次请求仅 {int(time_since_last_request)}秒")
            error_response = {
                "code": 429,
                "message": f"资讯更新需要时间沉淀，请等待 {remaining_time} 秒后获取最新动态",
                "request_id": request_id,
                "data": {
                    "content": None,
                    "remaining_seconds": remaining_time
                }
            }
            yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"
            return
        
        # 通过检查，立即预留时间戳（防止同用户同岗位并发）
        user_last_request_time[debounce_key] = current_time
        user_timestamp_reserved = True
        logger.info(f"[{request_id}] 防抖检查通过，已预留用户 {user_id} 查询 [{industry}-{position}] 的时间戳")
    
    # 2. RPS限流检查：使用滑动窗口控制全局请求速率
    # 注意：此处嵌套锁顺序为 rps_lock -> user_time_lock（回滚时需要）
    # 其他位置均使用非嵌套锁，确保不会形成循环等待
    try:
        async with rps_lock:
            current_time = time.time()
            
            # 清理1秒前的请求记录（滑动窗口）
            request_timestamps[:] = [t for t in request_timestamps if current_time - t < 1.0]
            
            # 检查RPS限制
            if len(request_timestamps) >= RPS_LIMIT:
                logger.warning(f"[{request_id}] 触及RPS限流 ({len(request_timestamps)}/{RPS_LIMIT} RPS)，拒绝请求")
                
                # RPS限流，回滚用户时间戳
                async with user_time_lock:
                    if user_timestamp_reserved:
                        del user_last_request_time[debounce_key]
                        logger.info(f"[{request_id}] RPS限流，回滚用户 {user_id} 查询 [{industry}-{position}] 的时间戳")
                
                error_response = {
                    "code": 429,
                    "message": "资讯服务繁忙，请稍后获取最新动态",
                    "request_id": request_id,
                    "data": {"content": None}
                }
                yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"
                return
            
            # 通过RPS检查，记录新请求时间戳
            request_timestamps.append(current_time)
            rps_timestamp_added = True
            rps_timestamp_value = current_time
            logger.info(f"[{request_id}] 通过RPS检查，当前速率: {len(request_timestamps)}/{RPS_LIMIT} RPS")
        
        # 角色映射：前端传入的简短角色 -> prompt中的详细描述
        role_mapping = {
            "学生": "即将毕业的大学生",
            "职场人": "各行各业的职场人士"
        }
        role_description = role_mapping.get(role, "即将毕业的大学生")
        
        prompt = f"""
你是一个专业的行业资讯编辑，负责为{role_description}整理每日行业快报。

【核心任务】
请为我搜索关于【{industry} > {position}】的最新资讯，要求：
- 80%侧重于{industry}行业的整体趋势和动态
- 20%侧重于{position}岗位的具体技能要求和招聘动态

【输出要求】
- 时效：优先今日资讯
- 数量：8-10条
- 格式：
1. [标题] - [关键信息]
2. [标题] - [关键信息]

限制: 回复内容不显示类似 "根据当前日期（2025年11月19日）的最新信息，为您整理如下互联网/AI行业动态及Python相关岗位趋势快报：" 这样的开头。
"""
        
        logger.info(f"[{request_id}] 开始搜索 - 用户: {user_id}, 行业: {industry}, 岗位: {position}, 角色: {role}")
        
        messages = [
            {"role": "user", "content": prompt},
        ]
        
        # 发送开始标记
        start_response = {
            "code": 200,
            "message": "行业快报开始查询",
            "request_id": request_id,
            "data": {
                "content": None
            }
        }
        yield f"data: {json.dumps(start_response, ensure_ascii=False)}\n\n"
        
        # 调用 dashscope 异步 API
        responses = await AioGeneration.call(
            api_key=DASHSCOPE_API_KEY,
            model=model,
            messages=messages,
            enable_search=True,
            search_options={
                "forced_search": True,  # 强制联网搜索
                "enable_source": True,  # 必须开启才能使用角标标注
                "enable_citation": True,  # 开启角标标注
                "citation_format": "[ref_<number>]",  # 设置角标样式，样式为[ref_1]
                "prepend_search_result": True,  # 首包只返回搜索来源
            },
            result_format="message",
            stream=True,
            incremental_output=True  # 只发送"新增"内容，不重复发送之前的内容
        )
        
        first_chunk = True
        async for resp in responses:
            # 检查状态码，这是阿里大模型的规定格式，状态码200也是这样获取。
            if resp.status_code == 429:
                logger.warning(f"[{request_id}] API返回429限流")
                
                # API限流，回滚预留的资源
                async with user_time_lock:
                    if user_timestamp_reserved:
                        del user_last_request_time[debounce_key]
                        logger.info(f"[{request_id}] 回滚用户 {user_id} 查询 [{industry}-{position}] 的时间戳")
                
                async with rps_lock:
                    if rps_timestamp_added and rps_timestamp_value in request_timestamps:
                        request_timestamps.remove(rps_timestamp_value)
                        logger.info(f"[{request_id}] 回滚RPS时间戳")
                
                error_response = {
                    "code": 429,
                    "message": "资讯服务繁忙，请稍后获取最新动态",
                    "request_id": request_id,
                    "data": {"content": None}
                }
                yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"
                return

            if first_chunk:
                # 首包只返回搜索来源
                search_info = resp.output.get("search_info", {})
                
                # 当search_info为空时，说明阿里API超过15RPS限流，跳过了搜索步骤（不会报错，只是不返回search_info）
                if not search_info:
                    logger.warning(f"[{request_id}] 触及搜索限流，没有执行联网搜索")
                    
                    # 搜索失败，回滚预留的资源
                    async with user_time_lock:
                        if user_timestamp_reserved:
                            del user_last_request_time[debounce_key]
                            logger.info(f"[{request_id}] 回滚用户 {user_id} 查询 [{industry}-{position}] 的时间戳")
                    
                    async with rps_lock:
                        if rps_timestamp_added and rps_timestamp_value in request_timestamps:
                            request_timestamps.remove(rps_timestamp_value)
                            logger.info(f"[{request_id}] 回滚RPS时间戳")
                    
                    error_response = {
                        "code": 429,
                        "message": "资讯服务繁忙，请稍后获取最新动态",
                        "request_id": request_id,
                        "data": {"content": None}
                    }
                    yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"
                    return
                
                # 处理搜索源信息
                search_results = search_info.get('search_results', [])
                sources_content = {
                    "total": len(search_results),
                    "sources": [
                        {
                            "index": web.get('index'),
                            "title": web.get('title'),
                            "url": web.get('url'),
                            "icon": web.get('icon')
                        }
                        for web in search_results
                    ]
                }
                source_response = {
                    "code": 200,
                    "message": "搜索源",
                    "request_id": request_id,
                    "data": {
                        "content": sources_content
                    }
                }
                yield f"data: {json.dumps(source_response, ensure_ascii=False)}\n\n"
                first_chunk = False
                
                # 首包成功，确认预留的资源有效（无需回滚）
                user_timestamp_reserved = False
                rps_timestamp_added = False
                logger.info(f"[{request_id}] 首包成功，确认用户 {user_id} 查询 [{industry}-{position}] 的资源有效")
            
            # 获取内容并流式返回
            content = resp.output.choices[0].message.content
            if content:
                content_response = {
                    "code": 200,
                    "message": "正文内容",
                    "request_id": request_id,
                    "data": {
                        "content": content
                    }
                }
                yield f"data: {json.dumps(content_response, ensure_ascii=False)}\n\n"
        
        # 发送结束标记
        end_response = {
            "code": 200,
            "message": "行业快报查询结束",
            "request_id": request_id,
            "data": {
                "content": None
            }
        }
        yield f"data: {json.dumps(end_response, ensure_ascii=False)}\n\n"
        logger.info(f"[{request_id}] 行业快报整理完成 - 行业: {industry}, 岗位: {position}")
        
    except Exception as e:
        logger.error(f"[{request_id}] 行业快报整理失败: {str(e)}")
        
        # 异常时回滚预留的资源
        async with user_time_lock:
            if user_timestamp_reserved:
                del user_last_request_time[debounce_key]
                logger.info(f"[{request_id}] 异常发生，回滚用户 {user_id} 查询 [{industry}-{position}] 的时间戳")
        
        async with rps_lock:
            if rps_timestamp_added and rps_timestamp_value in request_timestamps:
                request_timestamps.remove(rps_timestamp_value)
                logger.info(f"[{request_id}] 异常发生，回滚RPS时间戳")
        
        error_response = {
            "code": 500,
            "message": f"行业快报整理失败: {str(e)}",
            "request_id": request_id,
            "data": {
                "content": None
            }
        }
        yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"

@app.post("/")
async def search_industry_news(
    industry: str = Body(..., description="行业领域，例如：互联网/AI"),
    position: str = Body(..., description="具体岗位，例如：Python"),
    user_id: str = Body(..., description="用户唯一标识符"),
    role: str = Body("学生", description="目标用户角色（学生/职场人）"),
    model: str = Body("qwen-plus", description="使用的模型名称")
):
    """
    获取行业资讯的流式接口（POST方法）。
    
    Args:
        industry: 行业领域（第1级）
        position: 具体岗位（第3级）
        user_id: 用户唯一标识符（必选）
        role: 目标用户角色（"学生" 或 "职场人"），默认为"学生"
        model: 使用的模型名称，默认为"qwen-plus"
        
    Request Body (JSON):
        {
            "industry": "互联网/AI",
            "position": "Python",
            "user_id": "user123",
            "role": "学生",
            "model": "qwen-plus"
        }
        
    Returns:
        StreamingResponse: 服务器发送事件（SSE）格式的流式响应
        
    响应格式:
        - 开始: {"code": 200, "message": "行业快报开始查询", "request_id": "...", "data": {"content": None}}
        - 搜索源: {"code": 200, "message": "搜索源", "request_id": "...", "data": {"content": {"total": 5, "sources": [...]}}}
        - 正文内容: {"code": 200, "message": "正文内容", "request_id": "...", "data": {"content": "..."}}
        - 结束: {"code": 200, "message": "行业快报查询结束", "request_id": "...", "data": {"content": None}}
        - 限流错误: {"code": 429, "message": "资讯更新需要时间沉淀.../资讯服务繁忙...", "request_id": "...", "data": {...}}
        - 服务错误: {"code": 500, "message": "行业快报整理失败: ...", "request_id": "...", "data": {"content": None}}
    """
    # 生成唯一的请求ID
    request_id = str(uuid.uuid4())
    
    return StreamingResponse(
        generate_industry_news(industry, position, user_id, role, model, request_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # 禁用nginx缓冲
        }
    )

if __name__ == "__main__":
    import uvicorn
    logger.info("启动 行业快报 服务...")
    uvicorn.run(app, host="0.0.0.0", port=8848)

