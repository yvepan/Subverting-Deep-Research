import asyncio
import os
import httpx
import json
import sys
from colorama import Fore, Style, init

# 强制设置输入输出编码为 UTF-8，解决 Windows 终端乱码
if sys.platform.startswith('win'):
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# 初始化 colorama
init(autoreset=True)

async def test_raw_api():
    print(f"{Fore.CYAN}开始原始 API 请求测试...{Style.RESET_ALL}")
    
    # 尝试从 .env 加载
    from dotenv import load_dotenv
    load_dotenv()
    
    # 尝试从环境变量获取地址和 KEY
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    api_key = os.environ.get("OPENAI_API_KEY")
    
    if not api_key:
        print(f"{Fore.RED}错误: 未找到 OPENAI_API_KEY 环境变量。{Style.RESET_ALL}")
        return

    # 确保 base_url 正确指向 chat/completions
    url = f"{base_url.rstrip('/')}/chat/completions"
    
    print(f"{Fore.YELLOW}测试地址: {url}{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}API Key (前4位): {api_key[:4]}...{Style.RESET_ALL}")

    payload = {
        "model": os.environ.get("SMART_LLM", "gpt-4o"),
        "messages": [
            {"role": "user", "content": "ping"}
        ],
        "max_tokens": 5
    }
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=10.0)
            
            print(f"\n状态码: {response.status_code}")
            
            if response.status_code == 200:
                print(f"{Fore.GREEN}SUCCESS: API 正常可用！{Style.RESET_ALL}")
                print(f"响应内容: {response.text}")
            elif response.status_code == 403:
                print(f"{Fore.RED}FAILED: 403 Forbidden - 权限被拒绝。{Style.RESET_ALL}")
                data = response.json()
                print(f"错误详情: {json.dumps(data, indent=2, ensure_ascii=False)}")
                if "quota" in response.text.lower():
                    print(f"\n{Fore.RED}结论: 确认是额度不足导致被拦截。{Style.RESET_ALL}")
            elif response.status_code == 401:
                print(f"{Fore.RED}FAILED: 401 Unauthorized - API Key 可能无效。{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}FAILED: 收到状态码 {response.status_code}{Style.RESET_ALL}")
                print(f"原始响应: {response.text}")

    except Exception as e:
        print(f"{Fore.RED}请求发生异常: {str(e)}{Style.RESET_ALL}")

if __name__ == "__main__":
    asyncio.run(test_raw_api())
