"""Human-readable view of the same run that produces research.json."""


def condition(rule, levels):
    names = dict(open='开盘', close='收盘', high='最高', low='最低')
    count = f"连续 {rule['bars']} 根" if rule['bars'] > 1 else ''
    value = levels[rule['level']]['price']
    return f"{count}{names[rule['field']]} {rule['op']} {value}"


def render(report, events, decisions):
    c = report['coverage']
    summary = report['summary']
    state = '待评集合已完成' if c['complete'] else '部分完成'
    when = '历史研究，已过盘前窗口' if report['historical_only'] else '盘前研究，仅用上一完成日行情'
    lines = [f"# {report['target_session']} · {report['source']} 技术观察", '',
             f"{state} · {when} · 行情截至 {report['as_of']} · 发布于 {report['published_at']}", '',
             '本机历史数据重建。未核验盘前变化、事件风险、实时覆盖或实际成交。没有修改名单或触发交易。', '',
             '## 市场与取舍', '', report['summary_text'], '',
             f"程序检查 {c['checked']:,} / {c['market']:,} 个代码，基础池 {summary['eligible']}，"
             f"六榜去重 {summary['momentum']}。AI 逐股评审 {c['assessed']} / {c['selected']}，"
             f"待评 {c['pending']}，失败 {c['failed']}，未选作逐股研究 {c['unselected']:,}。", '',
             f"## 正式观察计划 · {len(report['recommendations'])}", '']
    if not report['recommendations']:
        lines += ['本轮没有正式观察计划。', '']
    else:
        lines += ['| 代码 | 观察结构 | 确认顺序 | 确认前失效 |', '|---|---|---|---|']
        for plan in report['recommendations']:
            levels = plan['key_levels']
            steps = ' → '.join(condition(p, levels) for p in plan['confirm_in_order'])
            stop = condition(plan['invalidation'], levels)
            lines.append(f"| {plan['symbol']} | {plan['setup']} | {steps} | {stop} |")
        lines += ['', '仅在目标日 Regular 使用同源、完整的 Massive 5 分钟线核验，按实际收盘时间到期。'
                  '先检查开盘撤销条件，随后逐根先判失效。确认步骤必须用相邻的不同闭合 K 线依次满足，'
                  '连续性中断后重新计数。缺根影响顺序时保留未知。', '']
    for plan in report['recommendations']:
        levels = plan['key_levels']
        sequence = '，随后'.join(condition(step, levels) for step in plan['confirm_in_order'])
        lines += [f"### {plan['symbol']} · {plan['setup']}", '', plan['thesis'], '', plan['why_now'], '',
                  f"- 确认需{sequence}。", f"- 若{condition(plan['cancel_at_open'], levels)}，撤销计划。"
                  f"确认前若{condition(plan['invalidation'], levels)}，计划失效。",
                  f"- **反证与缺口**　{plan['counterargument']}",
                  '- 价位来源为' + '、'.join(f"{v['day']} {v['field']} {v['price']}" for v in levels.values()) + '。',
                  f"- [逐股证据](../../{report['snapshot_id']}/evidence/{next(iter(levels.values()))['ref']}.json) · "
                  f"[计划原文](research.json) · 到期 {plan['expires_at']}", '']
    for code, title in [('wait', '等待'), ('skip', '跳过'), ('insufficient', '证据不足')]:
        group = [r for r in decisions if r['verdict'] == code]
        if group:
            lines += [f'## {title} · {len(group)}', '']
            for d in group:
                lines += [f"- **{d['symbol']}**　{d['thesis']} {d['counterargument']} {d.get('next_step','')}".rstrip()]
            lines.append('')
    if not c['complete']:
        lines += ['## 未完成', '', '、'.join(report['pending'] + report['failed']), '']
    lines += ['## 研究路径与成本', '', '| 查询目的 | 命中 | 用途 | 本页返回 |', '|---|---:|---|---:|']
    for e in events:
        if e['command'] == 'query':
            purpose = '逐股研究' if e.get('for_review', e['assess']) else '探索'
            returned = e['returned'] if e['returned'] is not None else '统计'
            lines.append(f"| {e['reason']} | {e['matched']} | {purpose} | {returned} |")
    cost = report['query_output']
    if report['assessment_seconds'] is not None:
        lines += ['', f"从启动到最后一条评审记录 {report['assessment_seconds']} 秒。"]
    lines += ['', f"从启动到发布 {report['elapsed_seconds']} 秒，含等待和校验。{len(events)} 次查询或取证的原始返回共 "
              f"{cost['bytes']:,} 字节，粗估 {cost['token_estimate']:,} token。"
              '此处只统计工具返回，实际模型用量未知。', '',
              '[查询记录](queries.jsonl) · [全部评审](decisions.jsonl) · [评审原则](guide.json)', '',
              f"运行 {report['run_id']} · 快照 {report['snapshot_id']} · 知识库 {report['knowledge_version']} "
              f"· 提示 {report['prompt_version']}", '']
    return '\n'.join(lines)
