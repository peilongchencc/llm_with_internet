# 行业资讯联网搜索 API 文档

## 📋 接口概述

基于大模型的联网搜索功能，为用户提供行业领域和具体岗位的最新资讯信息。采用 SSE (Server-Sent Events) 流式响应，实时返回搜索结果。

## 🔌 接口信息

### 基本信息

- **接口路径**: `https://test.interview.aistar.com/stream/search-industry-news/`
- **请求方法**: `POST`
- **Content-Type**: `application/json`
- **响应格式**: `text/event-stream` (SSE 流式响应)

---

## 📥 请求参数

### Request Body (JSON)

| 参数名 | 类型 | 必填 | 默认值 | 说明 |
|--------|------|------|--------|------|
| industry | string | ✅ 是 | - | 行业领域（如：互联网/AI、教育培训、金融科技等） |
| position | string | ✅ 是 | - | 具体岗位（如：Python、理科教师、数据分析师等） |
| user_id | string | ✅ 是 | - | 用户唯一标识符，用于防抖控制 |
| role | string | ❌ 否 | "学生" | 目标用户角色，可选值："学生" 或 "职场人" |

### 请求示例

```json
{
  "industry": "互联网/AI",
  "position": "Python",
  "user_id": "user_12345",
  "role": "学生"
}
```

---

## 📤 响应格式

### SSE 流式响应说明

接口采用 Server-Sent Events (SSE) 格式返回数据，每条消息格式为：

```
data: <JSON对象>\n\n
```

### 响应数据结构

每条消息的 JSON 结构：

```typescript
{
  "code": number,           // 状态码：200-成功, 429-限流, 500-错误
  "message": string,        // 消息类型标识
  "request_id": string,     // 请求唯一标识符
  "data": {
    "content": any | null   // 具体内容（根据message类型不同而不同）
  }
}
```

### 响应消息类型

#### 1. 开始标记

```json
{
  "code": 200,
  "message": "行业快报开始查询",
  "request_id": "uuid",
  "data": {
    "content": null
  }
}
```

#### 2. 搜索源信息

```json
{
  "code": 200,
  "message": "搜索源",
  "request_id": "uuid",
  "data": {
    "content": {
      "total": 5,
      "sources": [
        {
          "index": "ref_1",
          "title": "文章标题",
          "url": "https://example.com/article",
          "icon": "https://example.com/favicon.ico"
        }
      ]
    }
  }
}
```

#### 3. 正文内容（增量流式）

```json
{
  "code": 200,
  "message": "正文内容",
  "request_id": "uuid",
  "data": {
    "content": "资讯内容片段..."
  }
}
```

> **注意**: 正文内容采用增量输出，每次只返回新增部分，前端需要自行拼接。

#### 4. 结束标记

```json
{
  "code": 200,
  "message": "行业快报查询结束",
  "request_id": "uuid",
  "data": {
    "content": null
  }
}
```

---

## 界面Loading状态

由于联网搜索的搜索来源返回是瞬间的，但正文token的返回会稍慢，所以需要添加Loading状态，让用户知道正在查询资讯。

流程:

```mermaid
graph TD
    A[用户选择行业领域、具体岗位] --> B[点击确定按钮]
    B --> C[前端发送联网搜索请求]
    C --> D[界面显示:正在查询资讯，请稍后...]
    D --> E[捕获搜索来源返回消息]
    E --> F[在固定文本下方轮动展示网址<br/>样式类似于豆包]
    F --> G[捕获正文第一个token返回]
    G --> H[隐藏Loading状态]
    H --> I[开始流式输出正文内容]
```

## ⚠️ 错误响应

### 429 - 请求限流

#### 防抖限流（同用户同岗位30秒内重复请求）

```json
// 其中的时间(例如xx秒)是笔者返回的
{
  "code": 429,
  "message": "请求过于频繁，请在 25 秒后再试",
  "request_id": "uuid",
  "data": {
    "content": null,
    "remaining_seconds": 25
  }
}
```

#### 并发限流（全局RPS达到上限）

```json
{
  "code": 429,
  "message": "当前资讯查询人数较多，请稍后再试",
  "request_id": "uuid",
  "data": {
    "content": null
  }
}
```

#### API限流（上游服务限流）

```json
{
  "code": 429,
  "message": "当前资讯暂无更新，请稍后再试",
  "request_id": "uuid",
  "data": {
    "content": null
  }
}
```

### 500 - 服务器错误

```json
// 该错误为兜底错误，一般不会出现，如果出现，则说明我方系统异常或阿里服务异常，或者断网等情况。
{
  "code": 500,
  "message": "行业快报整理失败: 错误详情",
  "request_id": "uuid",
  "data": {
    "content": null
  }
}
```

### 504 - 网关超时（Nginx层）

当请求处理时间超过 **210 秒**（Nginx配置的 `proxy_read_timeout`）时，Nginx会直接返回HTTP 504状态码并中断SSE流。

**注意**：此时**不会返回**上述的JSON格式响应，而是Nginx的原生错误页面。

#### 前端如何识别

```javascript
// 方式1：通过HTTP状态码判断
const response = await fetch(url, {...});
if (response.status === 504) {
  console.error("请求超时（Nginx层），请稍后重试");
}

// 方式2：在SSE流中断时判断
response.data.on("error", (error) => {
  // 流中断，超时
  console.error("SSE流异常中断，超时");
});
```

---

## 💻 前端调用示例

### JavaScript (使用 Fetch API)

```javascript
async function fetchIndustryNews(industry, position, userId, role = "学生") {
  const url = "https://test.interview.aistar.com/stream/search-industry-news/";
  
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        industry,
        position,
        user_id: userId,
        role,
      }),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let fullContent = "";  // 用于拼接正文内容

    while (true) {
      const { done, value } = await reader.read();
      
      if (done) {
        console.log("Stream complete");
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      
      // 按行处理 SSE 数据
      const lines = buffer.split("\n");
      buffer = lines.pop(); // 保留未完成的行

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const dataStr = line.substring(6);
          
          try {
            const data = JSON.parse(dataStr);
            const { code, message, request_id, data: responseData } = data;
            
            switch (message) {
              case "行业快报开始查询":
                console.log("🚀 开始查询...", request_id);
                break;
              
              case "搜索源":
                const sources = responseData.content;
                console.log("🔍 搜索来源:", sources);
                // 显示搜索来源
                displaySources(sources);
                break;
              
              case "正文内容":
                const content = responseData.content;
                fullContent += content;  // 拼接内容
                // 实时显示内容
                displayContent(fullContent);
                break;
              
              case "行业快报查询结束":
                console.log("✅ 查询完成");
                break;
              
              default:
                // 处理错误码
                if (code === 429) {
                  console.warn("⚠️ 限流:", message);
                  const remainingSeconds = responseData.content?.remaining_seconds;
                  showError(message, remainingSeconds);
                } else if (code === 500) {
                  console.error("❌ 错误:", message);
                  showError(message);
                }
            }
          } catch (e) {
            console.error("JSON parse error:", e);
          }
        }
      }
    }
  } catch (error) {
    console.error("Fetch error:", error);
  }
}

// 示例：显示搜索来源
function displaySources(sources) {
  console.log(`共找到 ${sources.total} 个来源`);
  sources.sources.forEach(source => {
    console.log(`[${source.index}] ${source.title}`);
    console.log(`    ${source.url}`);
    console.log(`    图标: ${source.icon}`);
  });
}

// 示例：显示内容
function displayContent(content) {
  // 更新页面上的内容区域
  const contentElement = document.getElementById("industry-news-content");
  if (contentElement) {
    contentElement.textContent = content;
  }
}

// 示例：显示错误
function showError(message, remainingSeconds = null) {
  const errorMsg = remainingSeconds 
    ? `${message}（${remainingSeconds} 秒后重试）` 
    : message;
  alert(errorMsg);
}

// 调用示例
fetchIndustryNews("互联网/AI", "Python", "user_12345", "学生");
```

### TypeScript + Axios (带类型定义)

```typescript
import axios from 'axios';

// 类型定义
interface IndustryNewsRequest {
  industry: string;
  position: string;
  user_id: string;
  role?: "学生" | "职场人";
  model?: string;
}

interface Source {
  index: string;
  title: string;
  url: string;
  icon: string;
}

interface SourcesContent {
  total: number;
  sources: Source[];
}

interface ResponseData {
  code: number;
  message: string;
  request_id: string;
  data: {
    content: any;
    remaining_seconds?: number;
  };
}

// 消息处理回调
interface MessageHandlers {
  onStart?: (requestId: string) => void;
  onSources?: (sources: SourcesContent) => void;
  onContent?: (content: string, fullContent: string) => void;
  onComplete?: () => void;
  onError?: (code: number, message: string, remainingSeconds?: number) => void;
}

async function fetchIndustryNews(
  request: IndustryNewsRequest,
  handlers: MessageHandlers = {}
): Promise<void> {
  const url = "https://test.interview.aistar.com/stream/search-industry-news/";
  
  try {
    const response = await axios.post(url, request, {
      responseType: "stream",
      headers: {
        "Content-Type": "application/json",
      },
    });

    let buffer = "";
    let fullContent = "";

    response.data.on("data", (chunk: Buffer) => {
      buffer += chunk.toString();
      
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const dataStr = line.substring(6);
          
          try {
            const data: ResponseData = JSON.parse(dataStr);
            
            switch (data.message) {
              case "行业快报开始查询":
                handlers.onStart?.(data.request_id);
                break;
              
              case "搜索源":
                handlers.onSources?.(data.data.content);
                break;
              
              case "正文内容":
                fullContent += data.data.content;
                handlers.onContent?.(data.data.content, fullContent);
                break;
              
              case "行业快报查询结束":
                handlers.onComplete?.();
                break;
              
              default:
                if (data.code === 429 || data.code === 500) {
                  handlers.onError?.(
                    data.code,
                    data.message,
                    data.data.content?.remaining_seconds
                  );
                }
            }
          } catch (e) {
            console.error("JSON parse error:", e);
          }
        }
      }
    });

    response.data.on("end", () => {
      console.log("Stream ended");
    });

    response.data.on("error", (error: Error) => {
      console.error("Stream error:", error);
      handlers.onError?.(500, error.message);
    });
  } catch (error) {
    console.error("Request error:", error);
    throw error;
  }
}

// 使用示例
fetchIndustryNews(
  {
    industry: "互联网/AI",
    position: "Python",
    user_id: "user_12345",
    role: "学生",
  },
  {
    onStart: (requestId) => {
      console.log("开始查询，请求ID:", requestId);
    },
    onSources: (sources) => {
      console.log("搜索来源:", sources);
    },
    onContent: (chunk, fullContent) => {
      // chunk: 当前增量内容
      // fullContent: 拼接后的完整内容
      updateUI(fullContent);
    },
    onComplete: () => {
      console.log("查询完成");
    },
    onError: (code, message, remainingSeconds) => {
      if (remainingSeconds) {
        alert(`${message}（${remainingSeconds} 秒后重试）`);
      } else {
        alert(message);
      }
    },
  }
);
```

## 📝 重要说明

### 1. 限流机制

- **防抖限流**: 同一用户（`user_id`）查询相同行业和岗位，30秒内只能请求一次
- **并发限流**: 全局并发控制，RPS上限为14（避免触发上游API限流）
- **建议**: 前端应当在用户点击查询后，禁用按钮30秒，避免重复请求

### 2. 流式响应处理

- 正文内容采用**增量输出**，每次返回的是新增的内容片段
- 前端需要**自行拼接**所有正文内容，形成完整的资讯文本
- 使用 `message` 字段判断当前数据类型，不同类型的处理逻辑不同

### 3. 错误处理

- 遇到 `code: 429` 时，应当展示友好提示，并显示剩余等待时间
- 遇到 `code: 500` 时，应当提示用户稍后重试
- 网络异常时，建议实现重试机制（最多3次，间隔递增）

### 4. 内容格式

- 返回的资讯内容可能包含角标引用，格式为 `[ref_<number>]`（如 `[ref_1]`）
- 角标对应 `sources` 中的 `index` 字段，可以实现来源链接跳转
- 建议前端渲染时，将角标转换为可点击的链接

### 5. Nginx代理配置

服务通过 Nginx 代理，已配置以下 SSE 优化：
- `proxy_buffering off` - 禁用缓冲
- `proxy_cache off` - 禁用缓存
- `chunked_transfer_encoding on` - 启用分块传输
- `proxy_read_timeout 210s` - 读取超时210秒

前端无需特殊配置，正常发起 SSE 请求即可。

---