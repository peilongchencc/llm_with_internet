"""
Description: 基于大模型的联网搜索功能（异步版本），获取岗位相关的最新信息，呈现给用户。
Notes: 使用dashscope的AioGeneration可获得异步调用功能。
Reference: https://help.aliyun.com/zh/model-studio/web-search?spm=a2c4g.11186623.help-menu-2400256.d_0_1_8_0.522167a46pKidL&scm=20140722.H_2867560._.OR_help-T_cn~zh-V_1
"""

import os
import asyncio
from dashscope.aigc.generation import AioGeneration
from loguru import logger
from dotenv import load_dotenv

load_dotenv()


async def main():
    """异步调用阿里大模型联网搜索服务"""
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "北京现在的天气如何？"},
    ]

    # 当前团队中(其他项目) "qwen-plus" 模型用的较多，要防备该模型调用被限流。
    responses = await AioGeneration.call(
        # 若没有配置环境变量，请用百炼API Key将下行替换为：api_key="sk-xxx",
        api_key=os.getenv("DASHSCOPE_API_KEY"),
        model="qwen-plus",
        messages=messages,
        enable_search=True,
        search_options={
            "forced_search": True,  # 强制联网搜索
            "enable_source": True,       # 必须开启才能使用角标标注
            "enable_citation": True,     # 开启角标标注
            "citation_format": "[ref_<number>]", # 设置角标样式，样式为[ref_1]。"[<number>]" (默认): 样式为 [1]
            "prepend_search_result": True,  # 首包只返回搜索来源
        },
        result_format="message",
        stream=True,
        incremental_output=True  # 只发送"新增"内容，不重复发送之前的内容
    )

    first_chunk = True
    async for resp in responses:
        if first_chunk:
            # 首包只返回搜索来源
            # search_info 是一个字典，包含搜索来源的详细信息，如搜索结果的标题、URL、索引等，注意不含文章的具体内容。
            # 除了第一个chunk，其他chunk的search_info为空。
            search_info = resp.output.get("search_info", {})
            if search_info:
                print("=" * 20 + f"已阅读{len(search_info['search_results'])}个页面" + "=" * 20)
                for web in search_info['search_results']:
                    print(f"[{web['index']}]: [{web['title']}]({web['url']})")
                first_chunk = False
                print("=" * 20 + "回复内容" + "=" * 20)
        
        content = resp.output.choices[0].message.content
        print(content, end='')  # 进行content的拼接


if __name__ == "__main__":
    asyncio.run(main())