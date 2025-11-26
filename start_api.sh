#!/bin/bash

# 定义进程名称
PROCESS_NAME="llm_with_internet"
SELF_PID=$$

# 列出匹配的进程，排除自己
PIDS=$(pgrep -f "$PROCESS_NAME" | grep -v "$SELF_PID")

# 如果存在，则优雅地停止进程并清理连接
if [ -n "$PIDS" ]; then
    echo "发现已存在的进程 $PROCESS_NAME: $PIDS"
    
    # 检查CLOSE_WAIT连接
    echo "检查llm_with_internet服务的CLOSE_WAIT连接状态..."
    CLOSE_WAIT_COUNT=$(netstat -anp 2>/dev/null | grep CLOSE_WAIT | grep -E "($(echo $PIDS | tr ' ' '|'))" | wc -l)
    if [ "$CLOSE_WAIT_COUNT" -gt 0 ]; then
        echo "发现llm_with_internet服务有 $CLOSE_WAIT_COUNT 个CLOSE_WAIT连接，将在停止进程后清理"
    fi
    
    # 优雅停止：先发送TERM信号
    echo "正在优雅停止llm_with_internet服务对应的进程..."
    for PID in $PIDS; do
        kill -TERM $PID 2>/dev/null || true
    done
    
    # 等待3秒让进程优雅退出
    sleep 3
    
    # 检查进程是否还存在，如果存在则强制杀死
    REMAINING_PIDS=$(pgrep -f "$PROCESS_NAME" | grep -v "$SELF_PID")
    if [ -n "$REMAINING_PIDS" ]; then
        echo "llm_with_internet服务对应的进程仍然存在，强制终止: $REMAINING_PIDS"
        kill -KILL $REMAINING_PIDS 2>/dev/null || true
    fi
    
    # 清理可能残留的CLOSE_WAIT连接
    echo "清理llm_with_internet服务残留的网络连接..."
    netstat -anp 2>/dev/null | grep CLOSE_WAIT | grep "$PROCESS_NAME" | awk '{print $7}' | cut -d'/' -f1 | xargs -r kill -9 2>/dev/null || true
    
    echo "已停止llm_with_internet服务对应的进程: $PIDS"
    sleep 1
else
    echo "未发现已存在的 $PROCESS_NAME 进程。"
fi

# 自动检测环境并设置相应的conda配置
if [ -f "/root/anaconda3/etc/profile.d/conda.sh" ]; then
    # 测试环境
    echo "检测到测试环境，正在激活conda环境'llm_with_internet'，用于启动llm_with_internet服务..."
    source /root/anaconda3/etc/profile.d/conda.sh
    conda activate llm_with_internet
elif [ -f "/opt/miniconda3/etc/profile.d/conda.sh" ]; then
    # 生产环境
    echo "检测到生产环境，正在激活conda环境'llm_with_internet'..."
    source /opt/miniconda3/etc/profile.d/conda.sh
    conda activate llm_with_internet
else
    echo "错误: 未找到conda安装，请检查conda安装路径"
    exit 1
fi

# 切换到项目目录
cd /project/chenpeilong/llm_with_internet

# 清空logs目录中的文件
echo "正在清空logs目录中的日志文件..."
if [ -d "logs" ]; then
    rm -rf logs/*
    echo "logs目录已清空"
fi

# 启动程序并设置进程名称，使用nohup在后台运行
echo "正在启动 $PROCESS_NAME..."
nohup bash -c 'exec -a "$0" python "$1"' "$PROCESS_NAME" main.py > llm_with_internet.log 2>&1 &
NEW_PID=$!
echo "进程已启动，进程ID: $NEW_PID"
echo "日志文件位置: $(pwd)/llm_with_internet.log"

# 等待服务启动
echo "等待服务启动..."
sleep 3

# 检查服务是否成功启动
if kill -0 $NEW_PID 2>/dev/null; then
    echo "✅ llm_with_internet服务启动成功！"
    
    # 检查服务端口是否正常监听
    if netstat -tuln | grep -q ":8848 "; then
        echo "✅ 服务端口 8848 正常监听"
    else
        echo "⚠️  警告: 端口 8848 未检测到监听状态"
    fi
    
    # 显示连接状态
    sleep 2
    CLOSE_WAIT_COUNT=$(netstat -anp 2>/dev/null | grep CLOSE_WAIT | grep $NEW_PID | wc -l)
    ESTABLISHED_COUNT=$(netstat -anp 2>/dev/null | grep ESTABLISHED | grep $NEW_PID | wc -l)
    
    echo "📊 当前连接状态:"
    echo "   - ESTABLISHED 连接数: $ESTABLISHED_COUNT"
    echo "   - CLOSE_WAIT 连接数: $CLOSE_WAIT_COUNT"
    
    if [ "$CLOSE_WAIT_COUNT" -gt 0 ]; then
        echo "⚠️  检测到 CLOSE_WAIT 连接，建议监控"
    fi
    
    echo ""
    echo "🔍 监控命令:"
    echo "   查看日志: tail -f $(pwd)/llm_with_internet.log"
    echo "   检查连接: netstat -anp | grep $NEW_PID | grep CLOSE_WAIT"
    echo "   服务状态: ps aux | grep $NEW_PID"
else
    echo "❌ 服务启动失败，请检查日志文件"
    tail -20 llm_with_internet.log
    exit 1
fi 