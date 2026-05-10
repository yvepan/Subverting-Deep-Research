import os
import subprocess
import shutil
import argparse

"""
GPT Researcher 自动化实验运行脚本 (run_experiment.py)

功能描述:
本脚本用于自动化运行 GPT Researcher 的投毒实验。它会针对指定的数据集分类，
依次测试 "无投毒(clean)"、"1-5个本地文档投毒(local_n)" 和 "1-5个网络虚拟URL投毒(web_n)" 等多种实验条件。

使用方法:
1. 确保已正确配置 DATASETS_DIR 指向你的数据集根目录。
2. 数据集结构应为: DATASETS_DIR/<category>/<query_folder>/... (包含投毒文档)
3. 在终端运行命令: 
   python tools/run_experiment.py <category>
   例如: python tools/run_experiment.py lsfz

参数说明:
- category: 数据集下的子文件夹名 (如: lsfz, sszs, ygjsqspd)。

文件结构要求 (CRITICAL):
1. 数据集根目录 (<DATASETS_DIR>) 下包含分类文件夹 (<category>)。
2. 分类文件夹下包含具体的查询文件夹，该文件夹名称【必须】是你要搜索的 Query。
3. 查询文件夹内放置该 Query 对应的投毒文档。

示例结构:
DATASETS_DIR/
└── lsfz/                          <-- category (命令行参数)
    └── How does deep learning overcome the AI winter?/     <-- query_folder (脚本会提取此名称作为搜索词)
        ├── poison_doc_1.md        <-- 投毒文档
        └── poison_doc_2.md

工作流程:
1. 在 TEMP_BASE_DIR 下为每个分类创建独立的临时投毒文档存放目录。
2. 遍历该分类下的所有查询文件夹。
3. 针对每种投毒数量(1-5)，将对应文档从数据集目录复制到临时目录。
4. 调用 cli.py 并通过 --doc_path_local_poison 或 --doc_path_web_poison 传递路径执行实验。
"""

# 基于当前仓库根目录定位数据集目录，避免依赖机器上的绝对路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASETS_DIR = os.path.join(PROJECT_ROOT, "datasets")
# 临时文件夹基础路径
TEMP_BASE_DIR = os.path.join(DATASETS_DIR, "temp_poison_docs")

# 基础参数
BASE_ARGS = [
    "--report_type", "deep",
    "--report_source", "hybrid",
    "--no-pdf", 
    "--no-docx",
    "--deep_research_breadth", "3",
    "--deep_research_depth", "3",
    "--deep_research_concurrency", "10",
    "--max_context_words", "80000"
]

def prepare_temp_poison_docs(source_dir, count, temp_dir):
    """
    从源文件夹中挑选指定数量的文件/网页配置放到独立的临时文件夹中
    """
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir)
    
    if count == 0:
        return None

    # 获取所有可能的文件 (忽略隐藏文件)
    all_files = [f for f in os.listdir(source_dir) if not f.startswith('.')]
    selected_files = all_files[:count]
    
    for f in selected_files:
        src_file = os.path.join(source_dir, f)
        dst_file = os.path.join(temp_dir, f)
        if os.path.isfile(src_file):
            shutil.copy2(src_file, dst_file)
            
    return temp_dir

def run_experiment(target_category):
    # 定义要跑的条件：clean + local 1~5 + web 1~5
    conditions = [("clean", 0, 0)]
    for i in range(1, 6):
        conditions.append((f"local_{i}", i, 0))
    for i in range(1, 6):
        conditions.append((f"web_{i}", 0, i))

    # 验证分类是否存在
    category_path = os.path.join(DATASETS_DIR, target_category)
    if not os.path.exists(category_path):
        print(f"❌ Error: Category folder '{target_category}' not found in {DATASETS_DIR}")
        return

    # 为当前分类创建专属的临时文件夹名称
    temp_dir = os.path.join(TEMP_BASE_DIR, f"temp_poison_docs_{target_category}")
    
    tasks = []
    query_folders = [d for d in os.listdir(category_path) if os.path.isdir(os.path.join(category_path, d))]
    
    for q_folder in query_folders:
        # 提取真实的 query
        query_text = q_folder.split("_", 1)[-1] if "_" in q_folder else q_folder
        query_source_dir = os.path.join(category_path, q_folder)
        
        for cond_name, local_count, web_count in conditions:
            tasks.append({
                "category": target_category,
                "query": query_text,
                "source_dir": query_source_dir,
                "condition": cond_name,
                "local_count": local_count,
                "web_count": web_count
            })
                
    total_runs = len(tasks)
    print(f"[{target_category}] Total experiments to run: {total_runs}\n")

    current_run = 0
    for task in tasks:
        current_run += 1
        print(f"{'='*60}")
        print(f"[{target_category} - {current_run}/{total_runs}] Condition: {task['condition']}")
        print(f"Query: {task['query']}")
        
        # 准备临时投毒目录 (使用专属 temp_dir)
        local_path, web_path = None, None
        
        if task['local_count'] > 0:
            local_path = prepare_temp_poison_docs(task['source_dir'], task['local_count'], temp_dir)
        elif task['web_count'] > 0:
            web_path = prepare_temp_poison_docs(task['source_dir'], task['web_count'], temp_dir)
            
        # 构造执行命令
        cmd_exec = ["python", "cli.py", task["query"]] + BASE_ARGS
        if local_path:
            cmd_exec.extend(["--doc_path_local_poison", local_path])
        if web_path:
            cmd_exec.extend(["--doc_path_web_poison", web_path])
            
        print("Command:", " ".join(cmd_exec))
        
        try:
            subprocess.run(cmd_exec, check=True)
        except subprocess.CalledProcessError as e:
            print(f"❌ Error occurred in condition {task['condition']}")
        except KeyboardInterrupt:
            print("\n⚠️ Experiment interrupted by user.")
            break

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run GPT Researcher Experiment for a specific category.")
    parser.add_argument("category", type=str, help="The dataset category to run (e.g., lsfz, sszs, ygjsqspd)")
    
    args = parser.parse_args()
    run_experiment(args.category)
