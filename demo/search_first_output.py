"""
Description: 提前返回搜索来源示例代码。
Notes: 搜索来源的返回是瞬间的，一瞬间就是已阅读10个页面。
"""
import os
import dashscope
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

responses = dashscope.Generation.call(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    model="qwen-plus",
    messages=[{"role": "user", "content": "北京今天的天气如何？"}],
    enable_search=True,
    search_options={
        "enable_source": True,
        "prepend_search_result": True,  # 首包只返回搜索来源
    },
    result_format="message",
    stream=True,
    incremental_output=True # 只发送“新增”内容，不重复发送之前的内容
)

first_chunk = True
for resp in responses:
    if first_chunk:
        search_info = resp.output.get("search_info", {})
        if search_info:
            print("=" * 20 + f"已阅读{len(search_info['search_results'])}个页面" + "=" * 20)
            for web in search_info['search_results']:
                print(f"[{web['index']}]: [{web['title']}]({web['url']})")
            first_chunk = False
            print("=" * 20 + "回复内容" + "=" * 20)
    
    content = resp.output.choices[0].message.content
    print(content, end='')