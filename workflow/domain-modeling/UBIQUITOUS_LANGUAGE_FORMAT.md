# UBIQUITOUS_LANGUAGE.md 格式

## 结构

```md
# {上下文名称}

{一两句话说明该上下文是什么及为何存在.}

## 语言

**Order**:
{一两句话定义它是什么, 而不是做什么}
_避免_: Purchase, transaction

## 示例对话

{简短的开发者与领域专家对话, 展示术语自然互动与概念边界.}
```

## 编写规则

- **有立场且紧凑**: 同义概念选定唯一首选词, 其余入 `_避免_`; 含混冲突明确标出解决方式; 每条定义一两句话, 自然聚类时加小标题分组.
- **只收本项目特有领域概念**: 不收通用编程概念 (超时, 错误类型等); 上下文名沿用项目领域语言.

## 多上下文地图 (`docs/language/UBIQUITOUS_LANGUAGE_MAP.md`)

```md
# 上下文地图

## 上下文
- [Ordering](./contexts/ordering.md) - 接收并跟踪客户订单
- [Billing](./contexts/billing.md) - 生成发票并处理付款

## 关系
- **Ordering -> Billing**: Ordering 发出 `OrderPlaced` 事件, Billing 消费生成发票
```

示例里的 `./contexts/*.md` 是示意路径, 不是本仓库真实文件; 照抄前换成项目实际路径.
