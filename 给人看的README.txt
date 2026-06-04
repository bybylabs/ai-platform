后续修改算法模型指令：
请先读取以下文件：
- CLAUDE.md
- docs/algorithm-models.md（重点：第二节 ML Backend 协议规范）
- services/ml-backends/{具体服务}/PROGRESS.md
- services/ml-backends/{具体服务}/CLAUDE.md

我需要将 {服务名} 中的 {当前算法} 替换为 {新算法}。
要求：
1. 保持 /predict 和 /health 接口的输入输出格式不变
2. 只修改模型加载和推理逻辑部分
3. 完成后更新 PROGRESS.md