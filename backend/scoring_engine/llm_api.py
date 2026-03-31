"""LLM 大模型 API 调用封装（OpenAI兼容协议）

通过 OpenAI 兼容协议统一对接各家大模型：
- 智谱 GLM（base_url: https://open.bigmodel.cn/api/paas/v4）
- DeepSeek（base_url: https://api.deepseek.com）
- 通义千问（base_url: https://dashscope.aliyuncs.com/compatible-mode/v1）
- Moonshot / Kimi（base_url: https://api.moonshot.cn/v1）
- 本地 Ollama（base_url: http://localhost:11434/v1）
- OpenAI 原生（base_url: https://api.openai.com/v1）

所有配置通过 .env 环境变量统一管理：
- LLM_BASE_URL、LLM_API_KEY、LLM_MODEL
- LLM_TEMPERATURE、LLM_MAX_TOKENS、LLM_TOP_P

学校档次和加分项配置见 scoring_engine/school_config.json，可按需自定义。

失败自动重试最多3次。
"""

import json
import logging
import time
from pathlib import Path
from openai import OpenAI

logger = logging.getLogger("llm_api")

MAX_RETRIES = 3
RETRY_DELAY = 2

# 加载学校配置（从 JSON 文件，支持用户自定义）
_CONFIG_PATH = Path(__file__).parent / "school_config.json"
_school_config = None


def _load_school_config() -> dict:
    global _school_config
    if _school_config is None:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            _school_config = json.load(f)
    return _school_config


def _build_school_prompt_section() -> str:
    """从 school_config.json 动态生成 prompt 中的学校档次部分"""
    cfg = _load_school_config()
    lines = ["各档次学校名单和基础分：\n"]
    for tier in cfg["school_tiers"]:
        name = tier["name"]
        score = tier["base_score"]
        lines.append(f"【{name}】基础分 {score} 分：")
        if "schools" in tier:
            for region, schools in tier["schools"].items():
                lines.append(f"{region}：{'、'.join(schools)}")
        if "description" in tier:
            lines.append(tier["description"])
        if "extra_schools" in tier:
            lines.append(f"双非计算机强校：{'、'.join(tier['extra_schools'])}")
        lines.append("")
    lines.append(f"注意：{cfg.get('disambiguation_note', '')}")
    return "\n".join(lines)


def _build_bonus_prompt_section() -> str:
    """从 school_config.json 动态生成 prompt 中的加分项部分"""
    cfg = _load_school_config()
    lines = []
    for item in cfg["bonus_items"]:
        cat = item["category"]
        desc = item["description"]
        details = []
        for k, v in item.items():
            if k in ("category", "description"):
                continue
            details.append(f"{k} +{v}")
        lines.append(f"- {cat}（{desc}）：{'，'.join(details)}")
    cap = cfg.get("bonus_cap", 40)
    note = (
        "\n注意：\n"
        "- 加分要求简历中有明确证据，仅提到\u201c使用XX技术\u201d\u201c了解XX\u201d不算\n"
        f"- 加分项总额上限 {cap} 分\n"
        f"- 总分 = 基础分 + min(加分项之和, {cap})，封顶100"
    )
    lines.append(note)
    return "\n".join(lines)


def _create_client(base_url: str, api_key: str) -> OpenAI:
    return OpenAI(base_url=base_url, api_key=api_key)


def _call_llm(
    client: OpenAI,
    messages: list[dict],
    model: str,
    temperature: float = 0.1,
    max_tokens: int = 2000,
    top_p: float | None = 0.9,
) -> str:
    """调用 LLM API，带重试机制"""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # 构建请求参数，top_p 为 None 时不传递（Claude 不支持同时设置 temperature 和 top_p）
            params = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if top_p is not None:
                params["top_p"] = top_p

            response = client.chat.completions.create(**params)
            content = response.choices[0].message.content
            if not content or not content.strip():
                last_error = "LLM返回空内容"
                logger.warning("LLM返回空内容 (第%d次, model=%s)", attempt, model)
                if attempt < MAX_RETRIES:
                    time.sleep(RETRY_DELAY * attempt)
                continue
            return content.strip()
        except Exception as e:
            last_error = str(e)
            logger.warning("LLM API调用失败 (第%d次, model=%s): %s", attempt, model, e)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
    raise RuntimeError(f"LLM API调用失败（已重试{MAX_RETRIES}次, model={model}）: {last_error}")


def _parse_json_response(text: str) -> dict:
    """从API响应中提取JSON，兼容多种LLM输出格式"""
    import re

    text = text.strip()

    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # ```json ... ``` 格式
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.find("```", start)
        fragment = text[start:] if end == -1 else text[start:end]
        try:
            return json.loads(fragment.strip())
        except json.JSONDecodeError:
            pass

    # ``` ... ``` 格式
    if "```" in text:
        start = text.index("```") + 3
        end = text.find("```", start)
        fragment = text[start:] if end == -1 else text[start:end]
        try:
            return json.loads(fragment.strip())
        except json.JSONDecodeError:
            pass

    # 提取最外层 { ... }，处理中文引号等未转义情况
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        fragment = text[start:end]
        # 替换中文引号为英文引号（处理 LLM 输出不规范的引号）
        fragment = fragment.replace('"', '"').replace('"', '"')
        # 尝试解析，失败则尝试更激进地清理
        try:
            return json.loads(fragment)
        except json.JSONDecodeError:
            # 移除可能的问题字符，重新尝试
            fragment = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', fragment)  # 移除控制字符
            try:
                return json.loads(fragment)
            except json.JSONDecodeError:
                pass

    raise ValueError(f"无法从API响应中解析JSON: {text[:200]}")


def extract_info_and_ability(
    base_url: str, api_key: str, model: str, resume_markdown: str,
    temperature: float = 0.1, max_tokens: int = 2000, top_p: float = 0.9,
) -> dict:
    """合并版：一次 LLM 调用同时提取基础信息和计算能力得分。"""
    client = _create_client(base_url, api_key)
    school_section = _build_school_prompt_section()
    bonus_section = _build_bonus_prompt_section()
    prompt = f"""你是严格的简历评审员。请从简历中提取基础信息并计算能力得分，严格返回JSON，不要输出其他内容。

## 任务一：提取基础信息
- name: 候选人姓名，无法识别返回"未知"
- education: 学历数组（最多3条），每项含 degree/school/major
- work_experience: 工作经历数组（最多3条，取最重要的），每项含 company/position/description（description不超过30字）

## 任务二：计算能力得分

### 第一步：识别所有学历并确定基础分

找出候选人所有学历（本科、硕士、博士），分别判断每个学历的学校档次和对应基础分。
多学历加权规则：第一学历（本科）占 70% 权重，其余学历（硕士、博士）合计占 30% 权重。
仅有一个学历时直接使用该学历基础分。

{school_section}

示例：本科=普通本科(20)权重70% + 硕士=985(50)权重30% → 基础分 = 20×0.7 + 50×0.3 = 29

### 第二步：识别加分项（每项仅加一次，不重复，需简历中有明确证据）

{bonus_section}

### 第三步：确定优先级和建议
- ability_score >= 85 → candidate_priority="超高", suggestion="强烈推荐"
- 70 <= ability_score < 85 → candidate_priority="高", suggestion="推荐"
- 50 <= ability_score < 70 → candidate_priority="中", suggestion="可考虑"
- ability_score < 50 → candidate_priority="低", suggestion="不推荐"

## 输出格式（严格JSON，一次性返回所有字段）：
注意：ability_reason 不要写计算过程和分数细节，必须分【优势】和【不足】两部分论述。优势写候选人的核心背景亮点（学校档次、大厂经历、论文/竞赛等），不足写候选人的背景短板，各1-3条用分号分隔。
{{"name":"姓名","education":[{{"degree":"本科","school":"XX大学","major":"计算机"}}],"work_experience":[{{"company":"XX公司","position":"工程师","description":"负责XX开发"}}],"edu_list":[{{"degree":"本科","school":"XX大学","level":"普通本科","level_score":20}}],"base_score":20,"bonus_items":[{{"item":"大厂实习(字节跳动)","points":5}}],"bonus_total":5,"ability_score":25,"ability_reason":"【优势】有字节跳动实习经历【不足】普通本科背景；无顶会论文","school_level":"普通本科","candidate_priority":"低","suggestion":"不推荐"}}

简历：
""" + resume_markdown[:6000]
    messages = [{"role": "user", "content": prompt}]
    response = _call_llm(client, messages, model, temperature, max_tokens, top_p)
    result = _parse_json_response(response)
    # 后端校验：用基础分+加分项重新计算，防止LLM虚报
    result = _validate_ability_score(result)
    return result


def calculate_job_match_score(
    base_url: str, api_key: str, model: str,
    resume_markdown: str, jd_text: str, focus_points: str = "",
    temperature: float = 0.1, max_tokens: int = 2000, top_p: float = 0.9,
) -> dict:
    client = _create_client(base_url, api_key)
    focus_section = ""
    if focus_points:
        focus_section = "\n## 招聘方额外关注点：\n" + focus_points
    prompt = """你是严格的岗位匹配评审员。请按以下5个维度分别为候选人打分（每项0-100），然后我会加权计算总分。严格返回JSON，不要输出其他内容。

## 评分维度（每项独立评估，0-100）：
1. skill_match：核心技术栈/专业技能与岗位要求的匹配程度
2. experience_match：工作/项目/实习经历与岗位职责的相关程度
3. domain_match：行业领域与岗位方向的契合程度
4. depth_match：专业深度，是否有突出成果（论文、专利、大型项目、竞赛获奖等）
5. potential_match：成长潜力，学习能力和综合素质（跨领域经历、快速成长轨迹等）

## 评分标准（每个维度都必须独立判断）：
- 90-100：该维度完全匹配或远超要求
- 70-89：该维度较好匹配，基本满足要求
- 50-69：该维度部分匹配，有明显差距
- 30-49：该维度匹配较弱
- 0-29：该维度基本不匹配

注意：排除学校背景因素，仅评估经历/技能/项目。每个维度必须给出不同分数，不允许5个维度全部相同。

理由要求：必须分【优势】和【不足】两部分，各1-2条，每条不超过20字，用分号分隔。务必简短。

输出格式：{"skill_match":分数,"experience_match":分数,"domain_match":分数,"depth_match":分数,"potential_match":分数,"job_match_reason":"【优势】...【不足】..."}

岗位JD：
""" + jd_text + focus_section + "\n\n候选人简历：\n" + resume_markdown[:6000]
    messages = [{"role": "user", "content": prompt}]
    response = _call_llm(client, messages, model, temperature, max_tokens, top_p)
    result = _parse_json_response(response)

    # 从5个维度加权计算总分（权重从配置读取）
    from config import settings
    weights = {
        "skill_match": settings.JOB_MATCH_WEIGHT_SKILL,
        "experience_match": settings.JOB_MATCH_WEIGHT_EXPERIENCE,
        "domain_match": settings.JOB_MATCH_WEIGHT_DOMAIN,
        "depth_match": settings.JOB_MATCH_WEIGHT_DEPTH,
        "potential_match": settings.JOB_MATCH_WEIGHT_POTENTIAL,
    }
    total = 0
    for key, weight in weights.items():
        val = result.get(key, 0)
        if isinstance(val, (int, float)):
            val = max(0, min(100, val))
        else:
            val = 0
        total += val * weight

    result["job_match_score"] = round(total)
    return result


# 各档次基础分固定值
_LEVEL_SCORE = {
    "顶级名校": 60, "顶级": 60,
    "985档": 50, "985": 50,
    "211档": 40, "211": 40,
    "普通本科": 20, "普通": 20,
    "专科": 10, "无学历": 10,
}


def _validate_ability_score(result: dict) -> dict:
    """校验并修正LLM返回的能力得分，确保基础分+加分=总分"""

    # ---- 1. 从 edu_list 重新计算基础分（本科70%权重 + 其余30%权重） ----
    edu_list = result.get("edu_list", [])
    if edu_list:
        undergrad_score = None  # 本科
        other_scores = []       # 硕士/博士
        for edu in edu_list:
            level = edu.get("level", "")
            degree = edu.get("degree", "")
            # 匹配档次获取固定基础分
            score = None
            for key, fixed in _LEVEL_SCORE.items():
                if key in level:
                    score = fixed
                    break
            if score is None:
                score = min(edu.get("level_score", 20), 60)
            if "本科" in degree:
                undergrad_score = score
            else:
                other_scores.append(score)
        # 计算加权基础分（权重可配置）
        from config import settings
        ug_weight = settings.SCHOOL_WEIGHT_UNDERGRAD
        if undergrad_score is not None and other_scores:
            other_avg = sum(other_scores) / len(other_scores)
            base_score = round(undergrad_score * ug_weight + other_avg * (1 - ug_weight))
        elif undergrad_score is not None:
            base_score = undergrad_score
        elif other_scores:
            # 只有硕/博没有本科信息
            base_score = round(sum(other_scores) / len(other_scores))
        else:
            base_score = 20
    else:
        # 没有edu_list，回退到base_score字段，但做范围校验
        base_score = result.get("base_score", 20)
        base_level = result.get("base_level", result.get("school_level", ""))
        for key, fixed in _LEVEL_SCORE.items():
            if key in base_level:
                base_score = fixed
                break
        base_score = min(base_score, 60)

    # ---- 2. 校验加分项，单项上限15，总额上限40 ----
    bonus_items = result.get("bonus_items", [])
    capped_bonus = 0
    for item in bonus_items:
        pts = item.get("points", 0)
        if isinstance(pts, (int, float)):
            capped_bonus += min(max(pts, 0), 15)
    capped_bonus = min(int(capped_bonus), 40)

    # ---- 3. 计算总分 ----
    computed = min(base_score + capped_bonus, 100)
    result["base_score"] = base_score
    result["bonus_total"] = capped_bonus
    result["ability_score"] = computed

    # ---- 4. 根据校正后分数确定优先级和建议 ----
    score = computed
    from config import settings as _s
    if score >= _s.PRIORITY_THRESHOLD_SUPER_HIGH:
        result["candidate_priority"] = "超高"
        result["suggestion"] = "强烈推荐"
    elif score >= _s.PRIORITY_THRESHOLD_HIGH:
        result["candidate_priority"] = "高"
        result["suggestion"] = "推荐"
    elif score >= _s.PRIORITY_THRESHOLD_MEDIUM:
        result["candidate_priority"] = "中"
        result["suggestion"] = "可考虑"
    else:
        result["candidate_priority"] = "低"
        result["suggestion"] = "不推荐"

    # ---- 5. school_level 取最高学历档次 ----
    if edu_list:
        best_level = "普通本科"
        best_val = 0
        for edu in edu_list:
            level = edu.get("level", "")
            for key, fixed in _LEVEL_SCORE.items():
                if key in level and fixed > best_val:
                    best_val = fixed
                    best_level = key
        result["school_level"] = best_level

    return result
