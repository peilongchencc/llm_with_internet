"""
Description: 基于大模型的联网搜索功能，获取岗位相关的最新信息，呈现给用户。
Notes: 使用dashscope可获得较全功能，使用openai方式只能获得部分功能。
Reference: https://help.aliyun.com/zh/model-studio/web-search?spm=a2c4g.11186623.help-menu-2400256.d_0_1_8_0.522167a46pKidL&scm=20140722.H_2867560._.OR_help-T_cn~zh-V_1
"""

import os
import dashscope
from loguru import logger
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

# 格式: 2025-11-19 星期三
today = datetime.now().strftime("%Y-%m-%d")
weekday = ["一", "二", "三", "四", "五", "六", "日"][datetime.now().weekday()]
# print(f"今天日期：{today} 星期{weekday}")

# 不要第2级专业方向("category": "后端开发")，因为关于第2级专业方向的资讯比较少，而且第2级专业方向的资讯比较杂，会降低联网搜索的质量。
data = {
            "industry": "互联网/AI",           # 第1级：行业领域
            "position": "Python"               # 第3级：具体岗位
    }

role = "即将毕业的大学生"

# role = "各行各业的职场人士"

prompt = f"""
你是一个专业的行业资讯编辑，负责为{role}整理每日行业快报。

【核心任务】
请为我搜索关于【{data['industry']} > {data['position']}】的最新资讯，要求：
- 80%侧重于{data['industry']}行业的整体趋势和动态
- 20%侧重于{data['position']}岗位的具体技能要求和招聘动态

【输出要求】
- 时效：优先今日资讯
- 数量：8-10条
- 格式：
—————————
1. [标题] - [关键信息]
2. [标题] - [关键信息]
—————————

限制: 回复内容不显示类似 "根据当前日期（2025年11月19日）的最新信息，为您整理如下互联网/AI行业动态及Python相关岗位趋势快报：" 这样的开头。
"""

logger.info(f"Prompt: {prompt}")

messages = [
    {"role": "user", "content": prompt},
]

# 当前团队中(其他项目) "qwen-plus" 模型用的较多，要防备该模型调用被限流。
responses = dashscope.Generation.call(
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
    incremental_output=True # 只发送“新增”内容，不重复发送之前的内容
)

first_chunk = True
for resp in responses:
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