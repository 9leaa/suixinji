"""Model-first routing, bounded fallback, and evidence preservation."""
from agent.hooks import AgentRunContext

import pytest
from agent import query_agent as qa, query_intent as qi, query_pipeline as pipeline


@pytest.mark.parametrize('kind', ['preference', 'semantic', 'episodic', 'task', 'note'])
def test_five_intents_and_low_confidence_do_not_fall_back(monkeypatch, kind):
    calls = []
    def model(**kwargs):
        calls.append(kwargs)
        return {'intent': kind, 'confidence': .01, 'reason': '含义判断'}
    monkeypatch.setattr(qi, 'complete_json', model)
    decision = qi.classify_query_intent('短问题')
    assert (decision.intent, decision.intent_source, decision.confidence) == (kind, 'model', .01)
    assert calls[0]['timeout_seconds'] == qi.settings.QUERY_PLANNER_TIMEOUT_MS / 1000


@pytest.mark.parametrize('payload,error,reason', [
    (None, TimeoutError(), 'timeout'),
    (None, RuntimeError('offline'), 'call_error'),
    (None, ValueError('bad json'), 'invalid_json'),
    ({'intent': 'bogus', 'confidence': .5, 'reason': ''}, None, 'invalid_enum'),
    ({'intent': 'task'}, None, 'missing_field'),
    (None, RuntimeError('LLM did not return valid JSON object'), 'invalid_json'),
    (None, RuntimeError('LLM chat completion failed; cause=APITimeoutError.'), 'timeout'),
])
def test_failure_reason_and_rule_fallback(monkeypatch, payload, error, reason):
    def model(**kwargs):
        if error is not None:
            raise error
        return payload
    monkeypatch.setattr(qi, 'complete_json', model)
    decision = qi.classify_query_intent('我的任务进度')
    assert (decision.intent, decision.intent_source, decision.fallback_reason) == ('task', 'rule_fallback', reason)
    assert qi.classify_query_intent('量子纠缠').intent_source == 'rule_unmatched'


@pytest.fixture
def flow(monkeypatch):
    calls = []
    monkeypatch.setattr(qa, 'provisional_search', lambda *a, **k: [])
    monkeypatch.setattr(qa, 'wait_for_memory_barrier', lambda *a: {'status': 'ready'})
    monkeypatch.setattr(pipeline, 'classify_query_intent', lambda q: qi.IntentDecision('preference', 'model', .9))
    monkeypatch.setattr(qa, '_log_final_answer', lambda *a, **k: None)
    monkeypatch.setattr(qa, '_store_answer_evidence', lambda *a, **k: None)
    monkeypatch.setattr(pipeline, 'finish_trace', lambda *a: None)
    monkeypatch.setattr(qa, '_synthesize_answer', lambda *a, **k: '回答')
    state = pipeline.AskState('space', '李娜对民宿是什么态度？', AgentRunContext.create(space_id="space", run_type="query"), {'steps': []})
    def tool(space, action, args, **kwargs):
        calls.append((action, args))
        return [{'id': 'm1', 'memory_type': 'preference', 'content': '不喜欢民宿'}]
    monkeypatch.setattr(qa, '_run_tool', tool)
    return state, calls


@pytest.mark.parametrize('kind,tool', [('preference', 'memory_search'), ('semantic', 'memory_search'), ('episodic', 'memory_search'), ('task', 'task_status_search'), ('note', 'semantic_search')])
def test_model_intent_is_executed_without_simple_gate(monkeypatch, flow, kind, tool):
    state, calls = flow
    monkeypatch.setattr(pipeline, 'classify_query_intent', lambda q: qi.IntentDecision(kind, 'model', .1))
    pipeline.answer(state, 4)
    assert calls[0][0] == tool
    if kind in {'preference', 'semantic', 'episodic'}:
        assert calls[0][1]['memory_type'] == kind
    assert len(calls) == 1
    assert not any(s.get('output_summary', {}).get('entered') for s in state.trace['steps'])


def test_unmatched_queries_both_stores(monkeypatch, flow):
    state, calls = flow
    monkeypatch.setattr(pipeline, 'classify_query_intent', lambda q: qi.IntentDecision(None, 'rule_unmatched'))
    pipeline.answer(state, 4)
    assert [c[0] for c in calls] == ['memory_search', 'semantic_search']


def test_provisional_does_not_short_circuit_or_delete_sibling_memories(monkeypatch, flow):
    state, calls = flow
    monkeypatch.setattr(qa, 'provisional_search', lambda *a, **k: [{'id': 'note1', 'content': '原文'}])
    monkeypatch.setattr(qa, '_run_tool', lambda *a, **k: [
        {'id': 'm1', 'memory_type': 'preference', 'sources': [{'note_id': 'note1'}]},
        {'id': 'm2', 'memory_type': 'preference', 'sources': [{'note_id': 'note1'}]},
    ])
    pipeline.answer(state, 4)
    assert {e['id'] for e in state.evidence} == {'note1', 'm1', 'm2'}
    assert state.evidence[0]['provisional'] is True


def test_provisional_timeout_skips_remedy(monkeypatch, flow):
    state, calls = flow
    monkeypatch.setattr(qa, 'provisional_search', lambda *a, **k: [{'id': 'n1', 'content': '新记录'}])
    monkeypatch.setattr(qa, 'wait_for_memory_barrier', lambda *a: {'status': 'timeout'})
    monkeypatch.setattr(qa, '_run_tool', lambda *a, **k: [])
    monkeypatch.setattr(pipeline, 'remedy', lambda *a: pytest.fail('must skip remedy'))
    assert '长期记忆仍在更新' in pipeline.answer(state, 4)


def test_empty_results_have_one_fallback_and_two_remedy_calls(monkeypatch, flow):
    state, calls = flow
    def tool(space, action, args, **kwargs):
        calls.append((action, args))
        return []
    monkeypatch.setattr(qa, '_run_tool', tool)
    models = []
    def model(*a, **k):
        models.append(k)
        return {'action': 'search_notes', 'args': {'query': '另一种问法' + str(len(models))}}
    monkeypatch.setattr(qa, '_complete_json_with_hooks', model)
    pipeline.answer(state, 4)
    assert len(models) == 2
    assert [c[0] for c in calls] == ['memory_search', 'semantic_search', 'search_notes', 'search_notes']


def test_remedy_blocks_repeat_and_unknown_citations(monkeypatch, flow):
    state, calls = flow
    state.observations = [{'tool': 'semantic_search', 'args': {'query': state.question}, 'result': []}]
    decisions = iter([{'action': 'search_notes', 'args': {'query': state.question}}, {'final_answer': '伪造', 'evidence_ids': ['fake']}])
    monkeypatch.setattr(qa, '_complete_json_with_hooks', lambda *a, **k: next(decisions))
    assert pipeline.remedy(state, 4) is None
    assert calls == []


@pytest.mark.parametrize('kind,tool', [('preference', 'memory_history'), ('semantic', 'memory_history'), ('episodic', 'memory_history'), ('task', 'search_tasks')])
def test_history_remains_in_same_intent(kind, tool):
    route = qi.route_for_intent(qi.IntentDecision(kind, 'model'), '从开始到完成的过程', memory_min_score=.45, note_min_score=.55, top_k=5)
    assert route['action'] == tool
    assert route['history']


@pytest.mark.parametrize('question', ['/type 学习', '/tag Python', '/filter type=学习 tag=Python', 'type=学习'])
def test_exact_filter_bypasses_model(monkeypatch, flow, question):
    state, calls = flow
    state.question = question
    monkeypatch.setattr(pipeline, 'classify_query_intent', lambda q: pytest.fail('exact syntax must bypass'))
    pipeline.answer(state, 4)
    assert calls[0][0] == 'filter_notes'


def test_natural_type_word_is_not_exact_filter():
    assert pipeline.exact_route('类型是学习的笔记有什么') is None


def test_synthesis_rejects_unknown_ids(monkeypatch):
    monkeypatch.setattr(qa, '_complete_json_with_hooks', lambda *a, **k: {'final_answer': '无依据的回答', 'evidence_ids': ['fake']})
    observations = [{'tool': 'memory_search', 'result': [{'id': 'real', 'content': '实际记录'}]}]
    assert '无依据的回答' not in qa._synthesize_answer('问题', observations)


def test_synthesis_accepts_real_ids(monkeypatch):
    monkeypatch.setattr(qa, '_complete_json_with_hooks', lambda *a, **k: {'final_answer': '有依据的回答', 'evidence_ids': ['real']})
    assert qa._synthesize_answer('问题', [{'result': [{'id': 'real', 'content': '实际记录'}]}]) == '有依据的回答'


def memory_record():
    from memory.models import MemoryRecord
    return MemoryRecord('m', 's', 'semantic', '项目偏好调研', '项目偏好调研', .7, .9, 'active', None, None,
                        '2026-10-24T00:00:00+00:00', '2026-10-24T00:00:00+00:00', None, 0, 1)


def test_explicit_type_skips_keyword_bonus_and_keyword_penalty(monkeypatch):
    from memory import retriever
    assert retriever.score_memory('项目偏好', memory_record(), memory_type='semantic') > 0


@pytest.mark.parametrize('backend,mode', [('local', None), ('postgres', 'policy'), ('postgres', 'hybrid')])
def test_repository_passes_explicit_type_to_scoring(monkeypatch, backend, mode):
    from memory import retriever
    from memory.retrieval_models import MemoryRetrievalHit, MemoryQuerySpec
    if backend == 'local':
        from memory import repository as repo
    else:
        from repositories.postgres import memory as repo
        monkeypatch.setattr(repo, 'MEMORY_RETRIEVAL_MODE', mode)
    row = memory_record()
    monkeypatch.setattr(repo, 'list_memories', lambda *a, **k: [row])
    if mode == 'hybrid':
        monkeypatch.setattr(repo, '_safe_embedding', lambda *a, **k: None)
        monkeypatch.setattr(repo, 'hybrid_search_memory_hits', lambda *a, **k: [MemoryRetrievalHit(row, vector_rank=1, final_score=.5)])
    seen = []
    monkeypatch.setattr(retriever, 'score_memory', lambda q, r, **k: seen.append(k) or .9)
    assert repo.search_memories('s', '项目偏好', query_spec=MemoryQuerySpec(memory_type='semantic'), mark_access=False)
    assert seen == [{'memory_type': 'semantic'}]


@pytest.mark.parametrize('other_type', ['episodic', 'preference', 'task'])
def test_untyped_scoring_does_not_infer_type_from_keywords(monkeypatch, other_type):
    from dataclasses import replace
    from memory import retriever
    monkeypatch.setattr(retriever, '_overlap_score', lambda *args: .7)
    row = memory_record()
    # Equal evidence with different types receives equal relevance, even for "喜欢".
    assert retriever.score_memory('喜欢', row) == retriever.score_memory('喜欢', replace(row, memory_type=other_type))
    assert retriever.score_memory('喜欢', row, memory_type='semantic') > retriever.score_memory('喜欢', replace(row, memory_type=other_type), memory_type='semantic')


def test_card_source_citations_resolve_to_parent_and_keep_answer(monkeypatch):
    from agent.hooks import AgentRunContext
    context = AgentRunContext.create(space_id='s', run_type='query')
    observations = [{'tool': 'memory_search', 'result': [
        {'id': 'milk', 'memory_type': 'preference', 'content': '12岁之后不喜欢喝牛奶',
         'sources': [{'id': 'before', 'original_text': '12岁前喜欢喝牛奶'}],
         'details': [{'id': 'change', 'sources': [{'id': 'after', 'original_text': '12岁之后不喜欢喝牛奶'}]}]},
        {'id': 'yogurt', 'memory_type': 'preference', 'content': '抵触酸奶'},
    ]}]
    def model(*args, **kwargs):
        import json
        assert json.loads(kwargs['user_prompt'])['available_evidence_ids'] == ['milk', 'yogurt']
        return {'final_answer': '12岁之后，记录没有更具体的时间。', 'evidence_ids': ['milk', 'before', 'after', 'change']}
    monkeypatch.setattr(qa, '_complete_json_with_hooks', model)
    answer = qa._synthesize_answer('什么时候开始不喜欢喝牛奶？', observations, hook_context=context)
    assert answer == '12岁之后，记录没有更具体的时间。'
    assert context.metadata['answer_citation_ids'] == ['milk']
    assert not context.metadata.get('synthesis_degraded')
    state = pipeline.AskState('s', '问题', context, {'steps': []}, evidence=observations[0]['result'])
    assert pipeline.accept_answer(state, {'final_answer': '编造', 'evidence_ids': ['milk', 'unknown-source']}) is None
