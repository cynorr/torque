# Torque · Antigravity

遵循项目 [AGENTS.md](AGENTS.md) 的入口和写入边界。以独立 `@scan` 或 `@entry` 开头的指令分别读取 [scan](.agents/skills/scan/SKILL.md) 或 [entry](.agents/skills/entry/SKILL.md)，明确续接时沿用任务，不继承写权限。

使用 Gemini 执行正式研究时声明 `--source Gemini` 和实际 `--model`。不能确认模型时停止发布。处理已发布的研究时沿用其 source 和 run_id，禁止改写为当前执行者。
