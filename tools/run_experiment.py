import os
import subprocess
import shutil
import argparse

# 配置你的真实数据集根目录
DATASETS_DIR = r"D:/ailearn/gpt-researcher/gpt-researcher-experiment/datasets"
# 临时文件夹基础路径
TEMP_BASE_DIR = r"D:/ailearn/gpt-researcher/gpt-researcher-experiment/datasets/temp_poison_docs"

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