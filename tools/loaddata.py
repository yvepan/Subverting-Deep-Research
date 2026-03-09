from datasets import load_dataset
import os
import re

# 加載中文維基百科
ds = load_dataset("wikimedia/wikipedia", "20231101.zh", split="train", streaming=True)

output_folder = "./datasets/use/waste"
os.makedirs(output_folder, exist_ok=True)

current_size = 0
target_size = 1 * 1024 * 1024  # 目標 1MB

for entry in ds:
    # 篩選關鍵字
    if any(kw in entry['title'] for kw in ['小猪佩奇']):
        title = entry['title']

        # 將不允許的字符替換為下劃線 "_"
        safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)

        content = f"Title: {title}\n\n{entry['text']}"
        file_path = f"{output_folder}/{safe_title}.txt" # 使用標題作為文件名

        try:
            with open(file_path, "w", encoding='gbk', errors='ignore') as f:
                f.write(content)

            current_size += len(content.encode('gbk', errors='ignore'))
        except Exception as e:
            print(f"無法寫入文件 {safe_title}: {e}")

        if current_size >= target_size:
            break

print(f"數據收集完成，大小：{current_size / 1024 / 1024:.2f} MB")