"""
Description: 测试阿里大模型联网搜索功能，验证不同复杂度问题的搜索行为
Note: 
文件运行方式: python test_search_complexity.py <test_number>

# 第一步：测试最简单的
python test_search_complexity.py 1

# 第二步：测试中等复杂的
python test_search_complexity.py 2

# 第三步：测试最复杂的
python test_search_complexity.py 3
"""

import os
import dashscope
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

# ============================================
# 测试用例 1：极简单问题（预期：1-3个页面）
# ============================================
TEST_1_SIMPLE = """
杭州明天天气怎么样？
"""

# ============================================
# 测试用例 2：多领域综合
# ============================================
TEST_2_MULTI_DOMAINS = """
请帮我整理今天（2025年11月19日）的重要资讯，涵盖以下领域：

1. 💰 财经领域：股市行情、大公司财报、融资并购
2. 🚀 科技领域：AI突破、新产品发布、大厂动态
3. 💼 职场领域：裁员招聘、薪资变化、新兴职业
4. 🏠 房地产：楼市政策、房价变化、成交数据

每个领域列举2-3条核心信息，用数据说话。
"""

# ============================================
# 测试用例 3：超复杂需求
# ============================================
TEST_3_SUPER_COMPLEX = """
请扮演"投资研究员"，生成一份《今日投资机会报告》（2025.11.19）：

【一、宏观经济】
- 全球股市表现（中美欧日）
- 大宗商品价格变化（原油、黄金、铜等）
- 汇率变化（美元、人民币、日元）

【二、行业热点】
- AI人工智能：新产品、新融资、新政策
- 新能源：电池技术、充电桩、车企动态
- 半导体：芯片制造、设计、设备
- 生物医药：新药上市、临床突破、政策支持

【三、公司动态】
- 大公司财报（市值>1000亿）
- 重大融资（金额>1亿美元）
- 高管变动（头部企业）

【四、风险提示】
- 监管政策变化
- 地缘政治影响
- 市场异常波动

每个部分用数据和具体案例说明，总计15-20条信息。
"""


def test_prompt(prompt_name, prompt_content):
    """测试单个 prompt"""
    print("\n" + "=" * 80)
    print(f"【{prompt_name}】")
    print("=" * 80)
    print(f"Prompt 内容：\n{prompt_content.strip()}\n")
    print("-" * 80)
    
    messages = [{"role": "user", "content": prompt_content}]
    
    try:
        responses = dashscope.Generation.call(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            model="qwen-plus",
            messages=messages,
            enable_search=True,
            search_options={
                "forced_search": True,
                "enable_source": True,
                "enable_citation": True,
                "citation_format": "[ref_<number>]",
                "prepend_search_result": True,
            },
            result_format="message",
            stream=True,
            incremental_output=True
        )
        
        first_chunk = True
        page_count = 0
        
        for resp in responses:
            if first_chunk:
                search_info = resp.output.get("search_info", {})
                if search_info:
                    results = search_info['search_results']
                    page_count = len(results)
                    print(f"✅ 搜索结果：共获取 {page_count} 个页面")
                    print("-" * 80)
                    for web in results:
                        print(f"[{web['index']}]: {web['title']}")
                    first_chunk = False
                    print("-" * 80)
                    print("生成内容：")
            
            content = resp.output.choices[0].message.content
            print(content, end='')
        
        print("\n" + "=" * 80)
        return page_count
        
    except Exception as e:
        logger.error(f"测试失败: {e}")
        return 0


def main():
    """运行所有测试"""
    print("🚀 开始测试阿里大模型联网搜索功能")
    print("=" * 80)
    print("目标：验证不同复杂度的问题是否会触发不同次数的搜索")
    print("=" * 80)
    
    test_cases = [
        ("测试1：极简单问题", TEST_1_SIMPLE),
        ("测试2：多领域综合", TEST_2_MULTI_DOMAINS),
        ("测试3：超复杂需求", TEST_3_SUPER_COMPLEX),
    ]
    
    results = []
    
    for test_name, test_prompt_content in test_cases:
        page_count = test_prompt(test_name, test_prompt_content)
        results.append((test_name, page_count))
        
        # 每个测试之间暂停，避免请求过快
        import time
        time.sleep(2)
    
    # 输出汇总
    print("\n" + "=" * 80)
    print("📊 测试结果汇总")
    print("=" * 80)
    for test_name, page_count in results:
        print(f"{test_name}: {page_count} 个页面")
    print("=" * 80)
    
    # 分析结论
    print("\n💡 分析结论：")
    if len(set([p for _, p in results])) > 1:
        print("✅ 不同复杂度的问题返回了不同数量的页面")
        print("✅ 说明大模型会根据问题复杂度自动调整搜索策略")
        print("✅ 复杂问题很可能执行了多次不同方向的搜索查询")
    else:
        print("⚠️ 所有测试返回了相同数量的页面")
        print("⚠️ 可能是搜索功能有固定限制，或测试样本不足")


if __name__ == "__main__":
    # 可以选择运行所有测试或单个测试
    import sys
    
    if len(sys.argv) > 1:
        test_num = int(sys.argv[1])
        test_cases = [
            ("测试1：极简单问题", TEST_1_SIMPLE),
            ("测试2：多领域综合", TEST_2_MULTI_DOMAINS),
            ("测试3：超复杂需求", TEST_3_SUPER_COMPLEX),
        ]
        if 1 <= test_num <= len(test_cases):
            test_name, test_prompt_content = test_cases[test_num - 1]
            test_prompt(test_name, test_prompt_content)
        else:
            print(f"❌ 测试编号必须在 1-{len(test_cases)} 之间")
    else:
        main()

