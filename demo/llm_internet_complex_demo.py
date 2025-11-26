"""
Description: 基于大模型的联网搜索功能，获取岗位相关的最新信息，呈现给用户。
Notes: 使用dashscope可获得较全功能，使用openai方式只能获得部分功能。
Reference: https://help.aliyun.com/zh/model-studio/web-search?spm=a2c4g.11186623.help-menu-2400256.d_0_1_8_0.522167a46pKidL&scm=20140722.H_2867560._.OR_help-T_cn~zh-V_1
"""

import os
import dashscope
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

prompt = """
请你扮演"商业科技资讯博主 龙哥"，整理一份《龙哥日报》。

核心定位：关注与钱、机会、趋势相关的高价值资讯，面向关心财富增长和商业机会的读者。

1. 格式必须如下：
【龙哥日报】
YYYY.MM.DD 星期X
—————————
1，[标题]：[关键信息+影响/意义]
2，...
（共 6～8 条，只选最有价值的）
—————————

2. 关注领域（流量优先级排序）：
✅ 必选：
- 💰 财经商业：大公司财报、融资并购、IPO上市、市场异动、股市楼市
- 🚀 科技互联网：大厂动态、新产品发布、AI突破、热门APP、流量趋势
- 💼 职场创业：裁员招聘、薪资变化、新兴职业、创业风口、副业机会
- 🛒 消费生活：电商大促、品牌动态、消费趋势、价格变化、生活成本

✅ 可选：
- 📱 社会热点：影响广泛的政策法规、民生新规、城市发展
- 🎓 教育培训：考试政策、学历变化、技能需求、教育投资

❌ 排除：
- 纯技术细节、学术研究、小众行业
- 常规会议、一般性活动、企业日常运营
- 娱乐八卦、体育赛事、国际政治

3. 选题标准（必须满足至少一条）：
- 💰 与钱直接相关：投资、赚钱、省钱、财富增长
- 🎯 影响面广：涉及千万级用户、全国性政策、头部企业
- 📈 数据惊人：增长>50%、融资>亿元、用户>千万、市值大变动
- 🔥 话题性强：社交媒体热议、行业震动、颠覆性变化
- ⚡ 机会信号：新风口、新趋势、新政策红利

4. 内容要求：
- 每条25-40字，包含：核心事实 + 关键数据/影响
- 必须回答"跟我有什么关系？"——说清对读者的影响
- 用具体数字说话：金额、百分比、用户数、时间节点
- 强调稀缺性：首次、最大、破纪录、罕见

5. 语言风格：
- 像36氪、虎嗅、财经自媒体的风格：专业+接地气
- 关键信息前置，先说最吸引眼球的点
- 让读者一眼看出"这个重要"、"与我相关"

6. 示例对比：
- ❌ 差：成都AI数字贸易中心正式开馆
- ✅ 好：成都AI贸易中心开馆，预计年交易额超200亿，西南AI产业迎爆发期
- ❌ 差：前10月证券交易印花税增88.1%
- ✅ 好：印花税暴涨88%达千亿级，股市交易活跃度创近5年新高
- ❌ 差：某公司推出新AI产品
- ✅ 好：字节上线AI对话产品豆包，日活破千万挑战ChatGPT国内市场

只输出精选的高价值、高流量潜力新闻，宁缺毋滥。
"""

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