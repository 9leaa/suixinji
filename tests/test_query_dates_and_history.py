from types import SimpleNamespace
import pytest
from agent import query_agent as qa, query_dates as dates, query_pipeline as pipeline
from agent.hooks import AgentRunContext
from core.time_tools import resolve_range


def test_date_parameters_are_not_keyword_routing():
    span = dates.date_parameters('上周已完成的任务', now='2026-10-25T12:00:00+08:00')
    assert (span['start'], span['end']) == ('2026-10-12', '2026-10-18')
    assert dates.date_parameters('10月有哪些工作任务到期', now='2026-10-25')['end'] == '2026-10-31'
    assert resolve_range('2028年2月', '2026-10-25')['end'] == '2028-02-29'
    assert dates.date_parameters('任务完成了') is None
    with pytest.raises(ValueError):
        dates.date_parameters('13月有哪些任务', now='2026-10-25')


def test_transition_uses_source_time_not_version_write_time(monkeypatch):
    from memory import task_cards
    card = {'sources': [{'note_id': 'a', 'message_time': '2026-10-10'}, {'note_id': 'b', 'message_time': '2026-10-20'}, {'note_id': 'c', 'message_time': '2026-10-22'}], 'due_at': '2026-10-16', 'period_start': '2026-10-01', 'period_end': '2026-10-31'}
    versions = [SimpleNamespace(version=i, task_status=status, source_note_id=note, created_at='2026-10-25', source_note_ids=[]) for i, status, note in [(1, 'todo', 'a'), (2, 'done', 'b'), (3, 'done', 'c')]]
    monkeypatch.setattr(task_cards, 'project', lambda r: card)
    times = dates.task_dates(SimpleNamespace(versions=versions))
    assert times['completion_recorded'] == ['2026-10-20']
    span = dates.date_parameters('上周', now='2026-10-25')
    assert set(dates.task_date_matches(times, span)) == {'due', 'period'}
    # A period encompassing the range must count even if neither endpoint falls inside.
    assert times['first_recorded'] == '2026-10-10'


def test_preference_history_reads_details_not_versions(monkeypatch):
    monkeypatch.setattr(qa, '_memory_search_compat', lambda *a, **k: [{'id': 'milk', 'content': '牛奶', 'score': .9}])
    details = [dict(id=i, attitude=attitude, condition=condition, description='牛奶', status=status, sources=[{'note_id': i, 'message_time': ts}]) for i, attitude, condition, status, ts in [('after','不喜欢','12岁后','active','2026-10-22'),('before','喜欢','12岁前','history','2026-10-20'),('forgotten','喜欢','','forgotten','2026-10-19')]]
    record = SimpleNamespace(id='milk', space_id='s', memory_key_version='preference-card-v1', scope={'preference_card': {'subject': '用户', 'preference_object': '牛奶', 'details': details}})
    monkeypatch.setattr(qa, 'get_memory', lambda *a: record)
    rows = qa.memory_history('s', '我对牛奶的态度有什么变化？')
    assert [r['id'] for r in rows] == ['before','after']
    assert rows[0]['condition'] == '12岁前'
    assert rows[0]['source_note_ids'] == ['before']


def test_date_notes_owner_access_and_boundary(monkeypatch):
    from storage import note_storage
    monkeypatch.setattr(note_storage, 'load_queryable_index', lambda s: [
        {'id':'ok','text':'工作记录','ts':'2026-10-18T15:59:59+00:00','user_id':'alice'},
        {'id':'later','text':'下一周','ts':'2026-10-18T16:00:00+00:00','user_id':'alice'},
        {'id':'other','text':'别人的','ts':'2026-10-15','user_id':'bob'},
        {'id':'deleted','text':'已删','ts':'2026-10-15','user_id':'alice','status':'deleted'},
    ])
    span = dates.date_parameters('上周', now='2026-10-25')
    assert [r['id'] for r in dates.dated_notes('s',span,{'requester':'alice'})] == ['ok']


def inventory_state():
    context = AgentRunContext.create(space_id='s',run_type='query')
    context.metadata['query_constraints'] = {'task_inventory':[{'id':'first','number':1},{'id':'third','number':3}]}
    return pipeline.AskState('s','工作任务',context,{'steps':[]},evidence=[{'id':'first'},{'id':'third'}])


def test_inventory_selection_keeps_original_number():
    state = inventory_state()
    data = {'final_answer':'找到一项工作任务','evidence_ids':['third'],'selection_scope':'filtered','task_items':[{'number':3,'evidence_id':'third','text':'提交报告'}]}
    assert '任务 3：提交报告' in pipeline.accept_answer(state,data)
    data['task_items'][0]['number'] = 1
    assert pipeline.accept_answer(state,data) is None


def test_inventory_all_cannot_silently_drop_rows():
    state = inventory_state()
    assert pipeline.accept_answer(state,{'final_answer':'全部','evidence_ids':['third'],'selection_scope':'all','task_items':[{'number':3,'evidence_id':'third','text':'报告'}]}) is None


def test_date_interpretation_required_and_traced():
    state = pipeline.AskState('s','上周记录',AgentRunContext.create(space_id='s',run_type='query'),{'steps':[]},evidence=[{'id':'n'}])
    state.context.metadata['query_constraints']={'date_range':{'start':'2026-10-12','end':'2026-10-18'}}
    data={'final_answer':'按记录时间，有一条','evidence_ids':['n']}
    assert pipeline.accept_answer(state,data) is None
    assert pipeline.accept_answer(state,{**data,'interpretation':'recorded'})
    assert any(step['step']=='query_date_interpretation' for step in state.trace['steps'])


def test_history_filter_trace_explains_actual_rejection(monkeypatch):
    question = '官网登录的问题从开始到修好经历了什么？'
    rows = [{'id': 'v1', 'memory_id': 'login', 'memory_type': 'task',
             'content': '用户；修好官网登录的问题；待办；10月30日前要修好官网登录的问题，还没开始做。'}]
    monkeypatch.setattr(qa, '_run_tool', lambda *a, **k: rows)
    state = pipeline.AskState('s', question, None, {'steps': []})
    assert pipeline.run_tool(state, {'action': 'search_tasks', 'args': {'view': 'timeline'}}, 'primary') == []
    step = next(s for s in state.trace['steps'] if s['step'] == 'task_timeline_identity_checked')
    result = step['output_summary']
    assert result['input_count'] == 1 and result['output_count'] == 0
    decision = result['decisions'][0]
    assert decision['memory_id'] == 'login'
    assert decision['anchor'] == '官网登录问题从开始到修好'
    assert decision['overlap'] == .3 and decision['threshold'] == .45
    assert decision['score_fallback_eligible'] is False


def test_history_trace_distinguishes_gate_from_rank_selection(monkeypatch):
    from core import lifecycle
    events = []
    monkeypatch.setattr(lifecycle, 'event', lambda name, **kw: events.append((name, kw.get('output'))))
    monkeypatch.setattr(qa.settings, 'FACT_MEMORY_ENABLED', False)
    hits = [{'id': ident, 'content': content, 'score': score} for ident, content, score in
            [('unrelated', '厨房收纳盒', .95), ('lower', '登录修复', .6), ('selected', '登录修复', .9)]]
    monkeypatch.setattr(qa, '_memory_search_compat', lambda *a, **k: hits)
    monkeypatch.setattr(qa, 'get_memory', lambda ident: SimpleNamespace(space_id='s', memory_key_version='legacy',
        to_dict=lambda: {'id': ident, 'memory_type': 'task', 'versions': [{'id': ident+'-v1', 'content': '登录修复'}]}))
    result = qa.memory_history('s', '登录修复')
    assert result[0]['memory_id'] == 'selected'
    decisions = next(data['decisions'] for name, data in events if name == 'history_candidates_selected')
    assert decisions[0]['reason'] == '词法重合度低于 0.12'
    assert '排序未进入首条' in decisions[1]['reason']
    assert decisions[2]['accepted']
    expanded = next(data for name, data in events if name == 'history_versions_expanded')
    assert expanded['records'][0]['memory_id'] == 'selected'
