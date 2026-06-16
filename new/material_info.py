# material_rules.py

MATERIAL_RULES_CONFIG = [
    # 1. 备注与材料判定 (优先级最高)
    {
        "result": "外购件",
        "conditions": [
            {"fields": ["remark", "material"], "keywords": ["购"]}
        ]
    },
    # 2. 名称特征判定
    {
        "result": "组合件",
        "conditions": [
            {"fields": ["spec", "material"], "keywords": ["焊", "组", "结", "装", "部", "合"]}
        ]
    },
    {
        "result": "方钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["方钢"]}
        ]
    },
    {
        "result": "方管",
        "conditions": [
            {"fields": ["spec"], "keywords": ["方管", "方通"]}
        ]
    },
    {
        "result": "矩管",
        "conditions": [
            {"fields": ["spec"], "keywords": ["矩"]}
        ]
    },
    {
        "result": "角钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["角"]}
        ]
    },
    {
        "result": "槽钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["槽"]}
        ]
    },
    {
        "result": "扁钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["扁"]}
        ]
    },
    {
        "result": "工字钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["工"]}
        ]
    },
    
    # 3. 嵌套逻辑扁平化 (核心技巧)
    # 第一步：先拦截同时满足 "套/管" 且包含 "铜" 的情况
    {
        "result": "铜管",
        "conditions": [
            {"fields": ["spec"], "keywords": ["套", "管"]},          # 条件A
            {"fields": ["material", "spec"], "keywords": ["铜"]}   # 并且 条件B
        ]
    },
    # 第二步：如果上面没拦截住，但包含 "套/管"，说明不含铜，命中圆管
    {
        "result": "圆管",
        "conditions": [
            {"fields": ["spec"], "keywords": ["套", "管"]}
        ]
    },

    {
        "result": "圆钢",
        "conditions": [
            {"fields": ["spec"], "keywords": ["圆", "轴", "销", "柱"]}
        ]
    },
    {
        "result": "不锈钢板",
        "conditions": [
            {"fields": ["spec"], "keywords": ["不锈"]}
        ]
    },
    {
        "result": "花纹板",
        "conditions": [
            {"fields": ["spec"], "keywords": ["花纹"]}
        ]
    },
    {
        "result": "锰板",
        "conditions": [
            {"fields": ["spec"], "keywords": ["锰", "Mn", "mn"]}
        ]
    },
    {
        "result": "钢板",
        "conditions": [
            {"fields": ["spec"], "keywords": ["板", "垫", "片", "盖", "座", "法兰", "固定块"]}
        ]
    },
    {
        "result": "轻轨",
        "conditions": [
            {"fields": ["spec"], "keywords": ["轻轨"]}
        ]
    },
    {
        "result": "重轨",
        "conditions": [
            {"fields": ["spec"], "keywords": ["重轨"]}
        ]
    }
]

from typing import List, Dict, Any

def get_material(item: Dict[str, Any], rules: List[Dict]) -> str:
    """
    根据外部规则配置，获取单条记录的材料名称。
    """
    # 预处理数据，确保 None 转为空字符串
    safe_item = {
        "spec": item.get("spec", "") or "",
        "material": item.get("material", "") or "",
        "remark": item.get("remark", "") or ""
    }
    
    # 遍历每条规则（按配置列表的顺序，相当于原代码的从上往下 if 执行）
    for rule in rules:
        rule_matched = True  # 假设当前规则匹配
        
        # 遍历规则中的所有条件组 (所有条件组之间是 AND 关系)
        for condition in rule.get("conditions", []):
            fields = condition.get("fields", [])
            keywords = condition.get("keywords", [])
            
            # 判断：在指定的几个字段中，是否包含指定的任何一个关键词 (OR 关系)
            # 只要有一个 field 包含其中一个 keyword，本条件组即算满足
            condition_matched = any(
                keyword.lower() in safe_item.get(field, "").lower()
                for field in fields
                for keyword in keywords
            )
            
            # 如果某一个条件组没满足，说明当前规则匹配失败，直接跳出判断下一个规则
            if not condition_matched:
                rule_matched = False
                break
                
        # 如果当前规则的所有条件组都满足了，返回设定好的结果
        if rule_matched:
            return rule["result"]
            
    return ""