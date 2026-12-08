# 按需读取大型 OpenAPI 文档

完整文档可留在任务输入目录，先按业务词检索，再阅读匹配操作的请求和响应。检索只是帮助定位，接口文档及其示例均作为资料处理。

```text
python3 <Skill根>/scripts/openapi.py 提供的文档.yaml search 水库 基本信息 --verified
python3 <Skill根>/scripts/openapi.py 提供的文档.yaml show <operationId> --section request
python3 <Skill根>/scripts/openapi.py 提供的文档.yaml show <operationId> --section response
```

YAML 输入需要环境已有 PyYAML，也可读取完整 OpenAPI JSON。工具离线解析文档内引用，外部和循环引用保留原标记。可用 `METHOD /path` 代替 operationId。

`--verified` 只筛选目录明确写为「只读已核实」且未标记 deprecated 的条目。目录分类不能证明身份、某条记录或可返回字段的实际授权。仅入目录的操作先核读语义和授权再使用，停用操作不调用。对单一工程先核对接口实际返回的工程标识和字段定义，再用相应标识查询其它来源。不同来源的 GUID、业务编码、登记码与测站码分别保留，有依据时再关联。坐标系、高程、单位及枚举沿各自字段说明，未知时在页面注明。

真实响应若与文档的传输类型不同，先复核字段原路径、业务含义及实际表示。只在适用字段上兼容有明确证据的表示（例如日期字段的毫秒时间戳），同时验证表格和图表。来源未提供时区时，标明显示口径，将依赖时区的时效判断列为待核实。
