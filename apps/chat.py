"""User-facing conversation API. Never returns execution or configuration details."""
import os
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from apps.console import STATIC, Message, authorize, send
from repositories.postgres import lifecycle as store

router = APIRouter()
CHAT_MODES = ('ask', 'ingest', 'summary', 'task', 'rejected', '/type', '/tag', '/filter', '/feedback')
USER_COMMANDS = [
    {'command': '/ask', 'example': '/ask 我喜欢喝什么？', 'description': '从我的记录中寻找答案'},
    {'command': '/summary', 'example': '/summary 今天', 'description': '回顾今天、昨天或一周的记录'},
    {'command': '/type', 'example': '/type 生活 10', 'description': '按类型查找记录'},
    {'command': '/tag', 'example': '/tag 饮食 10', 'description': '按标签查找记录'},
    {'command': '/filter', 'example': '/filter type=生活 tags=饮食 match=any limit=10', 'description': '组合筛选记录'},
    {'command': '/feedback', 'example': '/feedback 这次回答漏掉了一条记录', 'description': '提交使用反馈'},
]


@router.get('/', include_in_schema=False)
def home():
    return RedirectResponse('/console', status_code=303)


@router.get('/chat', include_in_schema=False)
def page():
    if os.getenv('SUIXINJI_CONSOLE_ENABLED') != '1':
        raise HTTPException(404)
    return FileResponse(STATIC / 'chat.html', headers={'Cache-Control': 'no-store'})


def public_message(row):
    status = row.get('status')
    if row.get('error') or status == 'error':
        status = 'failed'
    elif status == 'completed':
        status = 'completed'
    else:
        status = 'processing'
    from apps.console_commands import user_answer
    answer = user_answer(row.get('answer') or '')
    if not answer and status == 'completed':
        answer = '已记下，之后可以随时提问。' if row.get('mode') == 'ingest' else '已处理。'
    return {'id': row['id'], 'text': row.get('text', ''), 'answer': answer,
            'created_at': row.get('created_at'), 'status': status}


@router.get('/api/chat/messages')
def history(offset: int = 0, limit: int = 30, tenant=Depends(authorize)):
    if offset < 0 or not 1 <= limit <= 100:
        raise HTTPException(422, 'invalid pagination')
    result = store.search_runs(tenant, offset=offset, limit=limit, modes=CHAT_MODES)
    return {'items': [public_message(r) for r in result['items']], 'total': result['total']}


@router.get('/api/chat/messages/{ident}')
def message(ident: str, tenant=Depends(authorize)):
    result = store.detail(ident, tenant)
    if result is None or result.get('mode') not in CHAT_MODES:
        raise HTTPException(404, '消息不存在')
    return public_message(result)


class ChatInput(BaseModel):
    text: str = Field(min_length=1, max_length=24000)
    mode: Literal['ask', 'ingest'] = 'ask'


@router.post('/api/chat/messages', status_code=202)
def submit(body: ChatInput, request: Request, tenant=Depends(authorize)):
    if body.text.strip().startswith('/') and body.text.strip().split()[0] not in {r['command'] for r in USER_COMMANDS}:
        raise HTTPException(403, '请使用命令菜单中的命令')
    result = send(Message(text=body.text, mode=body.mode), tenant, request)
    return {'id': result['trace_id']}


@router.get('/api/chat/commands')
def commands(tenant=Depends(authorize)):
    return USER_COMMANDS
